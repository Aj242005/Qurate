import { createSlice, createAsyncThunk, type PayloadAction } from '@reduxjs/toolkit';
import { logout } from './authSlice';
import { apiPrompt, apiChatHistory, apiFetch, type ChatThread, clearTokens, type QueryProgress } from '@/lib/api';

export interface ChatMessage {
  id: string;
  table?: string;
  role: 'user' | 'assistant';
  content: string;
  type: 'text' | 'table' | 'graph' | 'confirmation';
  response: unknown;
  timestamp: string;
}

type ChatRoot = { chat: ChatState };
interface ChatState {
  threads: ChatThread[];
  activeId: string;
  historyRequest?: string;
  promptRequest?: string;
  table?: string;
  historyError: boolean;
  saveError: boolean;
  hasEarlier?: boolean;
  loadingEarlier?: boolean;
  earlierError?: boolean;
  messages: ChatMessage[];
  isLoading: boolean;
  progress: QueryProgress[];
  error: string | null;
}

const initialState: ChatState = {
  threads: [], activeId: '', historyError: false, saveError: false,
  messages: [],
  isLoading: false,
  progress: [],
  error: null,
};

let messageIdCounter = 0;
function nextId() {
  return `msg_${Date.now()}_${messageIdCounter++}`;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function stringify(value: unknown): string {
  if (typeof value === 'string') return value;
  if (value === null || value === undefined) return '';
  return JSON.stringify(value);
}

/**
 * Attempts to parse a string as JSON. Returns the parsed value if it's
 * a record or array; returns null otherwise.
 */
function tryParseJSON(str: string): Record<string, unknown> | null {
  try {
    const parsed = JSON.parse(str);
    if (isRecord(parsed)) return parsed;
  } catch {
    // not valid JSON
  }
  return null;
}

/**
 * Resolves the "typed response" payload from a history entry's response field.
 *
 * The backend stores the response object as:
 *   { type: "text"|"table"|"graph", response: <actual payload> }
 *
 * But in some cases `response.response` is a STRINGIFIED JSON of the real payload
 * (backend bug), or the outer `type` is wrong (says "text" when it's actually "table").
 *
 * This function normalizes all those cases and returns:
 *   { type, payload } where payload is the final unwrapped value.
 */
function resolveTypedResponse(raw: unknown): { type: 'text' | 'table' | 'graph' | 'confirmation'; payload: unknown } {
  if (!isRecord(raw)) {
    // If raw is a string, try to parse it as JSON (backend sometimes stringifies the whole thing)
    if (typeof raw === 'string') {
      const parsed = tryParseJSON(raw);
      if (parsed) return resolveTypedResponse(parsed);
    }
    return { type: 'text', payload: raw };
  }

  // If it's a { type, response } wrapper from the backend
  if ('type' in raw && 'response' in raw) {
    const declaredType = raw.type;
    let innerPayload = raw.response;

    // If the inner payload is a string, try to parse it
    if (typeof innerPayload === 'string') {
      const parsed = tryParseJSON(innerPayload);
      if (parsed) innerPayload = parsed;
    }

    // If the inner payload is itself a { type, response } wrapper, recurse
    if (isRecord(innerPayload) && 'type' in innerPayload && 'response' in innerPayload) {
      return resolveTypedResponse(innerPayload);
    }

    // Detect actual type from the payload shape (override backend's declared type if wrong)
    const actualType = detectType(innerPayload, declaredType);
    return { type: actualType, payload: innerPayload };
  }

  // If it looks like table data directly
  if ('columns' in raw && 'rows' in raw) {
    return { type: 'table', payload: raw };
  }

  // If it looks like graph data directly
  if ('x' in raw && 'y' in raw) {
    return { type: 'graph', payload: raw };
  }

  // If it has a 'data' wrapper (from the prompt2query response envelope)
  if ('data' in raw && isRecord(raw.data)) {
    return resolveTypedResponse(raw.data);
  }

  return { type: 'text', payload: raw };
}

/**
 * Detect the actual type from the payload shape, overriding the declared type
 * if the data clearly contradicts it.
 */
function detectType(
  payload: unknown,
  declaredType: unknown
): 'text' | 'table' | 'graph' | 'confirmation' {
  if (isRecord(payload)) {
    if ('columns' in payload && 'rows' in payload) return 'table';
    if ('x' in payload && 'y' in payload) return 'graph';
  }

  if (declaredType === 'table' || declaredType === 'graph' || declaredType === 'text' || declaredType === 'confirmation') {
    return declaredType as 'text' | 'table' | 'graph' | 'confirmation';
  }

  return 'text';
}

/**
 * Normalize a single MongoDB history entry into a ChatMessage.
 */
function historyEntryToChatMessage(entry: Record<string, unknown>): ChatMessage {
  const role: 'user' | 'assistant' =
    entry.role === 'user' ? 'user' :
    entry.role === 'assistant' ? 'assistant' :
    (entry.sender === 'user' ? 'user' : 'assistant');

  const timestamp = stringify(entry.timestamp || entry.created_at || new Date().toISOString());

  if (role === 'user') {
    // For user messages, content is the prompt text
    const text = stringify(entry.content ?? entry.message ?? entry.prompt ?? entry.query ?? '');
    return {
      id: String(entry.id || nextId()),
      role: 'user',
      content: text,
      table: typeof entry.table === 'string' ? entry.table : undefined,
      type: 'text',
      response: text,
      timestamp,
    };
  }

  // For assistant messages, resolve the typed response from the response field
  const rawResponse = entry.response;
  const { type, payload } = resolveTypedResponse(rawResponse);

  // For the display content string:
  // - For text type: use the payload directly if it's a string, otherwise the content field
  // - For table/graph: use the content field (human-readable summary) if available
  let content: string;
  if (type === 'text') {
    content = typeof payload === 'string' ? payload : stringify(entry.content ?? payload);
  } else {
    // For table/graph, prefer the content field as a human-readable label
    content = typeof entry.content === 'string' && entry.content
      ? entry.content
      : `${type} result`;
  }

  return {
    id: String(entry.id || nextId()),
    role: 'assistant',
    content,
    type,
    response: payload,
    timestamp,
  };
}

/**
 * Extract the history items array from the API response.
 * The backend wraps it as { status, message, anotherValid: [...] }
 */
function extractHistoryItems(data: unknown): unknown[] {
  if (Array.isArray(data)) return data;
  if (!isRecord(data)) return [];

  for (const key of ['anotherValid', 'data', 'messages', 'history', 'chat_history', 'chats']) {
    const candidate = data[key];
    if (Array.isArray(candidate)) return candidate;
    if (isRecord(candidate)) {
      const nested = extractHistoryItems(candidate);
      if (nested.length > 0) return nested;
    }
  }

  return [];
}

/**
 * Normalize the full API response into an array of ChatMessages.
 */
function normalizeHistory(data: unknown): ChatMessage[] {
  return extractHistoryItems(data).flatMap((item) => {
    if (!isRecord(item)) return [];
    return [historyEntryToChatMessage(item)];
  });
}

export const sendPrompt = createAsyncThunk(
  'chat/sendPrompt',
  async (prompt: string, { dispatch, rejectWithValue, getState, requestId }) => {
    const { activeId, table } = (getState() as ChatRoot).chat;
    // Add user message immediately
    const userMsg: ChatMessage = {
      id: nextId(),
      role: 'user',
      content: prompt,
      table,
      type: 'text',
      response: prompt,
      timestamp: new Date().toISOString(),
    };
    dispatch(addMessage(userMsg));

    try {
      const res = await apiPrompt(prompt, activeId, table, (message) => {
        if ((getState() as ChatRoot).chat.promptRequest === requestId) dispatch(setProgress(message));
      });

      // Handle auth failures returned as HTTP 200 with error status in body
      if (res.data.status === 404 || res.data.status === 401 || res.data.status === 410) {
        clearTokens();
        window.location.href = '/login';
        return rejectWithValue('Session expired. Please log in again.');
      }

      if (res.data && res.data.data) {
        const { type, payload } = resolveTypedResponse(res.data.data);
        const starter = isRecord(res.data.data) && typeof res.data.data.starter === 'string'
          ? res.data.data.starter
          : typeof payload === 'string' ? payload : `${type} result`;
        const assistantMsg: ChatMessage = {
          id: nextId(),
          role: 'assistant',
          content: starter,
          type,
          response: payload,
          timestamp: new Date().toISOString(),
        };
        return { assistantMsg, saved: res.data.saved !== false };
      }
      return rejectWithValue(res.data?.message || 'Failed to get response');
    } catch (error) {
      if (error instanceof TypeError || (error instanceof DOMException && error.name === 'NetworkError')) {
        return rejectWithValue('The connection was interrupted. Check this chat before retrying. Changes still require confirmation.');
      }
      return rejectWithValue(error instanceof Error ? error.message : 'Could not reach Qurate. Please try again.');
    }
  },
  { condition: (_, { getState }) => {
    const state = (getState() as ChatRoot).chat;
    return Boolean(state.activeId && !state.isLoading && !state.historyRequest && !state.historyError);
  } }
);


export function newChatId() {
  return crypto.randomUUID().replaceAll('-', '');
}

// No id means the account or workspace changed. Never reuse the old sidebar.
export const openChat = createAsyncThunk('chat/open', async (id?: string) => {
  let threads: ChatThread[] | undefined;
  if (!id) {
    const res = await apiFetch<{data: ChatThread[]}>('/chats');
    if (!res.ok || !Array.isArray(res.data.data)) throw new Error('Chats unavailable');
    threads = res.data.data;
    id = threads![0]?.id;
  }
  if (!id) return { id: newChatId(), threads, messages: [], more: false };
  const res = await apiChatHistory(id);
  if (!res.ok || res.data.status !== 200) throw new Error('Chat unavailable');
  return { id, threads, messages: normalizeHistory(res.data), more: res.data.more };
});

export const loadEarlier = createAsyncThunk('chat/earlier', async (id: string) => {
  const res = await apiChatHistory(id, 200);
  if (!res.ok || res.data.status !== 200) throw new Error('History unavailable');
  return normalizeHistory(res.data);
});

const chatSlice = createSlice({
  name: 'chat',
  initialState,
  reducers: {
    addMessage(state, action: PayloadAction<ChatMessage>) {
      state.messages.push(action.payload);
    },
    selectTable(state, action: PayloadAction<string | undefined>) {
      state.table = action.payload;
    },
    startChat(state, action: PayloadAction<string>) {
      return { ...initialState, activeId: action.payload, threads: state.threads, table: state.table };
    },
    renameThread(state, action: PayloadAction<{id:string; title:string}>) {
      const item = state.threads.find(t => t.id === action.payload.id);
      if (item) item.title = action.payload.title;
    },
    removeThread(state, action: PayloadAction<{id: string; next: string}>) {
      state.threads = state.threads.filter(t => t.id !== action.payload.id);
      if (state.activeId === action.payload.id) {
        return { ...initialState, activeId: action.payload.next, threads: state.threads, table: state.table };
      }
    },
    setProgress(state, action: PayloadAction<QueryProgress>) {
      state.progress.push(action.payload);
      if (state.progress.length > 8) state.progress.shift();
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(logout, () => initialState)
      .addCase(openChat.pending, (state, action) => ({
        ...initialState, historyRequest: action.meta.requestId,
        activeId: action.meta.arg || '', threads: action.meta.arg ? state.threads : [],
        table: action.meta.arg ? state.table : undefined,
      }))
      .addCase(openChat.fulfilled, (state, action) => {
        if (state.historyRequest !== action.meta.requestId) return;
        state.historyRequest = undefined;
        state.messages = action.payload.messages;
        state.hasEarlier = action.payload.more;
        state.activeId = action.payload.id;
        if (action.payload.threads) state.threads = action.payload.threads;
      })
      .addCase(openChat.rejected, (state, action) => {
        if (state.historyRequest !== action.meta.requestId) return;
        state.historyRequest = undefined;
        state.historyError = true;
      })
      .addCase(loadEarlier.pending, state => {
        state.loadingEarlier = true;
        state.earlierError = false;
      })
      .addCase(loadEarlier.rejected, (state, action) => {
        if (action.meta.arg !== state.activeId) return;
        state.loadingEarlier = false;
        state.earlierError = true;
      })
      .addCase(loadEarlier.fulfilled, (state, action) => {
        if (action.meta.arg !== state.activeId) return;
        state.loadingEarlier = false;
        const first = state.messages[0];
        const start = action.payload.findIndex(m => m.timestamp === first?.timestamp && m.role === first.role);
        if (start > 0) state.messages.unshift(...action.payload.slice(0, start));
        state.hasEarlier = false;
      })
      .addCase(sendPrompt.pending, (state, action) => {
        state.promptRequest = action.meta.requestId;
        state.isLoading = true;
        state.progress = [{ stage: 'start', detail: 'Starting your request' }];
        state.error = null;
      })
      .addCase(sendPrompt.fulfilled, (state, action) => {
        if (state.promptRequest !== action.meta.requestId) return;
        state.isLoading = false;
        state.progress = [];
        const { assistantMsg, saved } = action.payload;
        state.messages.push(assistantMsg);
        state.saveError = !saved;
        if (saved) {
          const existing = state.threads.find(t => t.id === state.activeId);
          state.threads = state.threads.filter(t => t.id !== state.activeId);
          state.threads.unshift({
            id: state.activeId, title: existing?.title ?? action.meta.arg.trim().slice(0, 80),
            updated: assistantMsg.timestamp,
          });
        }
      })
      .addCase(sendPrompt.rejected, (state, action) => {
        if (state.promptRequest !== action.meta.requestId) return;
        state.isLoading = false;
        state.progress = [];
        state.error = String(action.payload || 'Could not reach Qurate.');
      });
  },
});

export const { addMessage, startChat, setProgress, selectTable, renameThread, removeThread } = chatSlice.actions;
export default chatSlice.reducer;
