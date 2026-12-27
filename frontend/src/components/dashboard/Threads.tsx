import { useState } from 'react';
import { Check, Ellipsis, MessageSquare, Pencil, Search, Trash2, X } from 'lucide-react';
import { useDispatch, useSelector } from 'react-redux';
import type { AppDispatch, RootState } from '@/store/store';
import { newChatId, openChat, removeThread, renameThread } from '@/store/chatSlice';
import { apiClearHistory, apiFetch, chatHeaders, type ChatThread } from '@/lib/api';

export default function Threads({ onChat }: { onChat: () => void }) {
  const { threads, activeId, isLoading, historyRequest } = useSelector((s: RootState) => s.chat);
  const dispatch = useDispatch<AppDispatch>();
  const [filter, setFilter] = useState('');
  const [editing, setEditing] = useState('');
  const [title, setTitle] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const disabled = busy || isLoading || Boolean(historyRequest);
  const results = threads.filter(t => t.title.toLowerCase().includes(filter.trim().toLowerCase()));

  async function change(thread: ChatThread, deleting: boolean) {
    if (disabled || (deleting && !window.confirm('Delete “' + thread.title + '” and all its messages? This cannot be undone.'))) return;
    setBusy(true);
    setError('');
    try {
      const res = deleting ? await apiClearHistory(thread.id) :
        await apiFetch<{status: number}>('/chat-history', {
          method: 'PUT', headers: chatHeaders(thread.id), body: { title: title.trim() },
        });
      if (!res.ok || res.data.status !== 200) throw new Error();
      if (deleting) dispatch(removeThread({ id: thread.id, next: newChatId() }));
      else dispatch(renameThread({ id: thread.id, title: title.trim() }));
      setEditing('');
      setFilter('');
    } catch { setError('Could not update this chat. Please try again.'); }
    finally { setBusy(false); }
  }
  return <section aria-label="Conversations" className="threads">
    <h2>Chats</h2>
    {threads.length > 0 && <label className="thread-search">
      <Search size={15} />
      <input type="search" placeholder="Search chats" aria-label="Search chats" value={filter} onChange={e => setFilter(e.target.value)} />
    </label>}
    {!results.length && !historyRequest && <p>{threads.length ? 'No matching chats.' : 'Your first question starts a saved chat.'}</p>}
    {results.map(t => editing === t.id ?
      <form key={t.id} onSubmit={e => { e.preventDefault(); void change(t, false); }}>
        <input autoFocus aria-label="Chat name" required maxLength={100} value={title} onChange={e => setTitle(e.target.value)}
          onKeyDown={e => { if (e.key === 'Escape') setEditing(''); }} />
        <button disabled={!title.trim() || disabled} aria-label="Save chat name"><Check size={16} /></button>
        <button type="button" disabled={disabled} aria-label="Delete chat" onClick={() => change(t,true)}><Trash2 size={15} /></button>
        <button type="button" aria-label="Cancel editing" onClick={() => setEditing('')}><X size={16}/></button>
      </form> :
      <div key={t.id} className="thread-row" data-active={activeId === t.id}>
        <button disabled={disabled && activeId !== t.id} title={t.title} aria-current={activeId === t.id}
          onClick={() => { if (activeId !== t.id) dispatch(openChat(t.id)); onChat(); }}>
          <MessageSquare size={14} /><span>{t.title}</span>
        </button>
        <button disabled={disabled} aria-label={'Rename or delete ' + t.title} title="Rename or delete chat"
          onClick={() => { setEditing(t.id); setTitle(t.title); setError(''); }}>
          {activeId === t.id ? <Pencil size={14} /> : <Ellipsis size={16} />}
        </button>
      </div>)}
    {error && <p role="alert">{error}</p>}
  </section>;
}
