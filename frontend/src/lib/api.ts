
import { loginDestination } from './authNavigation';

const configuredBaseUrl = import.meta.env.VITE_BASE_URL?.replace(/\/+$/, '');
const BASE_URL = configuredBaseUrl || (import.meta.env.PROD ? '' : 'http://localhost:1008');

function apiUrl(path: string) {
  if (import.meta.env.PROD && !configuredBaseUrl) {
    throw new Error('VITE_BASE_URL must point to the deployed Qurate API.');
  }
  return `${BASE_URL}${path}`;
}

type FetchOptions = {
  method?: string;
  headers?: Record<string, string>;
  body?: unknown;
  isFormData?: boolean;
};

function getTokens() {
  return {
    accessToken: localStorage.getItem('accessToken') || '',
    refreshToken: localStorage.getItem('refreshToken') || '',
  };
}

function setTokens(access: string, refresh: string) {
  if (access) localStorage.setItem('accessToken', access);
  if (refresh) localStorage.setItem('refreshToken', refresh);
}

export function clearTokens() {
  localStorage.removeItem('accessToken');
  localStorage.removeItem('refreshToken');
  localStorage.removeItem('qurate_active_workspace');
}

export function getActiveWorkspaceId() {
  return localStorage.getItem('qurate_active_workspace') || '';
}

export function setActiveWorkspaceId(workspaceId: string) {
  if (workspaceId) localStorage.setItem('qurate_active_workspace', workspaceId);
  else localStorage.removeItem('qurate_active_workspace');
  window.dispatchEvent(new Event('qurate:workspace-changed'));
}

function workspaceHeaders(path: string): Record<string, string> {
  const workspaceId = getActiveWorkspaceId();
  if (!workspaceId || path.startsWith('/workspaces') || path.startsWith('/invitations') || path.startsWith('/billing/')) return {};
  return { 'X-Workspace-Id': workspaceId };
}

async function tryRefresh(): Promise<boolean> {
  const { refreshToken } = getTokens();
  if (!refreshToken) return false;

  try {
    const res = await fetch(apiUrl('/refresh'), {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        refreshtoken: refreshToken,
      },
    });
    if (!res.ok) return false;

    let newAccess = '';
    let newRefresh = '';

    try {
      const data = await res.clone().json() as ApiResponse;
      if (data && data.anotherValid && typeof data.anotherValid === 'object') {
        const tokens = data.anotherValid as Record<string, string>;
        newAccess = tokens.accessToken || tokens.accesstoken || '';
        newRefresh = tokens.refreshToken || tokens.refreshtoken || '';
      }
    } catch {
      // Some deployments return rotated tokens only in response headers.
    }

    if (!newAccess || !newRefresh) {
      newAccess = res.headers.get('accesstoken') || '';
      newRefresh = res.headers.get('refreshtoken') || '';
    }

    if (res.ok && newAccess && newRefresh) {
      setTokens(newAccess, newRefresh);
      return true;
    }
    return false;
  } catch {
    return false;
  }
}

let refreshPromise: Promise<boolean> | null = null;

function refreshOnce() {
  refreshPromise ??= tryRefresh().finally(() => {
    refreshPromise = null;
  });
  return refreshPromise;
}

export async function apiFetch<T = unknown>(
  path: string,
  options: FetchOptions = {}
): Promise<{ ok: boolean; status: number; data: T; headers: Headers }> {
  let { accessToken } = getTokens();
  const publicAuth = path === '/login' || path === '/sign-up' || path.startsWith('/auth/email/');

  const headers: Record<string, string> = {
    ...(options.isFormData ? {} : { 'Content-Type': 'application/json' }),
    ...(!publicAuth && workspaceHeaders(path)),
    ...options.headers,
  };

  if (!publicAuth && accessToken && path !== '/billing/catalog' && !path.startsWith('/billing/quote?')) {
    headers['accesstoken'] = accessToken;
  }

  const fetchOpts: RequestInit = {
    method: options.method || 'GET',
    cache: 'no-store',
    headers,
  };

  if (options.body !== undefined) {
    fetchOpts.body = options.isFormData
      ? (options.body as FormData)
      : JSON.stringify(options.body);
  }

  let res = await fetch(apiUrl(path), fetchOpts);

  // Handle expired access token — try refresh
  if (!publicAuth && res.status === 410) {
    if (await refreshOnce()) {
      accessToken = getTokens().accessToken;
      headers.accesstoken = accessToken;
      res = await fetch(apiUrl(path), { ...fetchOpts, headers });
    }
  }

  // Handle tampered/invalid token
  if (!publicAuth && (res.status === 401 || res.status === 410)) {
    clearTokens();
    window.location.assign(loginDestination(window.location));
    return { ok: false, status: res.status, data: {} as T, headers: res.headers };
  }

  let data: T;
  try {
    data = await res.json();
  } catch {
    data = {} as T;
  }

  return { ok: res.ok, status: res.status, data, headers: res.headers };
}

// ── Typed API Functions ──

export type CodePayload = { email: string; code: string; challenge_id: string };
export type LoginPayload = { email: string; password: string } | CodePayload;
export type EmailChallenge = { challenge_id: string; resend_after: number; expires_in: number };
export type Delivery = 'configured' | 'testing' | 'unavailable';

export async function emailAuth<T>(action: 'request' | 'reset' | 'status', body?: unknown): Promise<T> {
  const res = await apiFetch<T & { detail?: string }>('/auth/email/' + action, {
    method: action === 'status' ? 'GET' : 'POST', body,
  });
  if (!res.ok) {
    throw new Error(typeof res.data?.detail === 'string' ? res.data.detail : 'Email authentication is unavailable. Try again later.');
  }
  return res.data;
}

export interface SignUpPayload {
  name: string;
  email: string;
  password: string;
  phone_number?: number;
  gender?: string;
  purpose?: string;
}

export interface ApiResponse {
  status: number;
  message: string;
  anotherValid?: unknown;
}

export interface PromptResponse {
  saved?: boolean;
  status: number;
  message: string;
  data: {
    type: 'text' | 'table' | 'graph' | 'confirmation';
    response: unknown;
    starter?: string;
  };
}

export interface ChatHistoryItem {
  role: 'user' | 'assistant';
  content: string;
  response: {
    type: 'text' | 'table' | 'graph' | 'confirmation';
    response: unknown;
    starter?: string;
  };
  timestamp: string;
}

export async function apiLogin(payload: LoginPayload) {
  const res = await apiFetch<ApiResponse & { detail?: string }>('code' in payload ? '/auth/email/verify' : '/login', {
    method: 'POST',
    body: payload,
  });

  // Extract tokens from body, fallback to headers
  let accessToken = '';
  let refreshToken = '';

  const data = res.data;
  if (data && data.anotherValid && typeof data.anotherValid === 'object') {
    const tokens = data.anotherValid as Record<string, string>;
    accessToken = tokens.accessToken || tokens.accesstoken || '';
    refreshToken = tokens.refreshToken || tokens.refreshtoken || '';
  }

  if (!accessToken || !refreshToken) {
    accessToken = res.headers.get('accesstoken') || '';
    refreshToken = res.headers.get('refreshtoken') || '';
  }

  if (res.ok && data?.status === 200 && accessToken && refreshToken) {
    setTokens(accessToken, refreshToken);
  } else if (res.ok && data?.status === 200) {
    return {
      ...res,
      ok: false,
      data: { ...data, message: 'The server did not return a valid session.' },
    };
  }

  return res;
}

export async function apiSignUp(payload: SignUpPayload) {
  return apiFetch<ApiResponse>('/sign-up', {
    method: 'POST',
    body: payload,
  });
}

export type QueryProgress = { stage: string; detail: string };

export interface ChatThread { id: string; title: string; updated: string }

export function chatHeaders(id: string) {
  return { 'X-Chat-Id': id };
}

export async function apiPrompt(prompt: string, id: string, table: string | undefined, onProgress: (message: QueryProgress) => void) {
  const scope = { ...workspaceHeaders('/prompt2query/stream'), ...chatHeaders(id) };
  const fetchStream = () => fetch(apiUrl('/prompt2query/stream'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', accesstoken: getTokens().accessToken, ...scope },
    body: JSON.stringify({ prompt, table }),
  });
  let res = await fetchStream();
  if (res.status === 410) {
    if (await refreshOnce()) {
      res = await fetchStream();
    } else {
      clearTokens();
      window.location.assign('/login');
      throw new Error('Your session expired. Please sign in again.');
    }
  }
  if (res.status === 401 || res.status === 410) {
    clearTokens();
    window.location.assign('/login');
    throw new Error('Session expired');
  }
  if (!res.ok || !res.body) throw new Error('Could not start the query stream');

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  while (true) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value, { stream: !done });
    buffer = buffer.replace(/\r\n/g, '\n');
    let boundary: number;
    while ((boundary = buffer.indexOf('\n\n')) >= 0) {
      const frame = buffer.slice(0, boundary).replace(/\r/g, '');
      buffer = buffer.slice(boundary + 2);
      const event = frame.match(/^event: (.+)$/m)?.[1];
      const data = frame.match(/^data: (.+)$/m)?.[1];
      if (!data) continue;
      const parsed = JSON.parse(data);
      if (event === 'progress') {
        if (parsed && typeof parsed === 'object' && typeof parsed.stage === 'string' && typeof parsed.detail === 'string') {
          onProgress?.(parsed as QueryProgress);
        }
      }
      if (event === 'result') {
        // We have the terminal event. A later transport reset must not discard an approval.
        void reader.cancel().catch(() => undefined);
        return { ok: true, status: 200, data: parsed as PromptResponse, headers: res.headers };
      }
      if (event === 'error') throw new Error(String(parsed));
    }
    if (done) break;
  }
  throw new Error('The connection closed before your answer arrived. Check this chat before retrying.');
}

export async function apiSummarizeResult(type: 'table' | 'graph', starter: string, data: unknown) {
  return apiFetch<{ status: number; message: string; detail?: string; anotherValid?: { summary?: string } }>(
    '/summarize-result',
    { method: 'POST', body: { type, starter, data } },
  );
}

export async function apiConfirmOperation(id: string, token: string, code?: string) {
  return apiFetch<{ status: number; message: string; data?: { type: 'text'; response: string } }>(
    '/confirm-operation',
    { method: 'POST', headers: chatHeaders(id), body: { token, code } },
  );
}

export async function apiRequestOperationCode(id: string, token: string) {
  return apiFetch<{ status: number; message: string }>(
    '/operation-code', { method: 'POST', headers: chatHeaders(id), body: { token } },
  );
}

export interface SavedDashboard {
  dashboard_id: string;
  title: string;
  presentation: 'table' | 'graph';
}

export interface SavedDashboardResult {
  dashboard_id: string;
  title: string;
  type: 'table' | 'graph';
  response: unknown;
}

export async function apiListDashboards() {
  return apiFetch<{ status: number; data: SavedDashboard[] }>('/dashboards');
}

export async function apiGetDashboard(id: string) {
  return apiFetch<{ status: number; message?: string; data?: SavedDashboardResult }>(`/dashboards/${encodeURIComponent(id)}`);
}

export async function apiChatHistory(id: string, limit = 30) {
  return apiFetch<{ status: number; message: string; anotherValid: ChatHistoryItem[]; more?: boolean }>(
    '/chat-history?limit=' + limit, { headers: chatHeaders(id) }
  );
}

export async function apiClearHistory(id: string) {
  return apiFetch<ApiResponse>('/chat-history', { method: 'DELETE', headers: chatHeaders(id) });
}

export async function apiUploadExcel(file: File) {
  const formData = new FormData();
  formData.append('file', file);

  return apiFetch<ApiResponse>('/upload-excel', {
    method: 'POST',
    body: formData,
    isFormData: true,
  });
}
