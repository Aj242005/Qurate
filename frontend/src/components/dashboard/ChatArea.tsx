import { useEffect, useRef, useState } from 'react';
import { useDispatch, useSelector } from 'react-redux';
import { motion } from 'motion/react';
import { Check, Database, FileSpreadsheet, LoaderCircle, Sparkles } from 'lucide-react';
import type { RootState } from '@/store/store';
import type { AppDispatch } from '@/store/store';
import { loadEarlier, sendPrompt } from '@/store/chatSlice';
import type { QueryProgress } from '@/lib/api';
import TextMessage from './TextMessage';
import TableMessage from './TableMessage';
import GraphMessage from './GraphMessage';
import ConfirmationMessage from './ConfirmationMessage';

function QueryActivity({ steps }: { steps: QueryProgress[] }) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(() => setSeconds((current) => current + 1), 1000);
    return () => window.clearInterval(timer);
  }, []);
  const visible = steps.slice(-5);
  const latest = visible.at(-1)?.detail || 'Starting your request';

  return <div className="w-full max-w-xl border border-[var(--border)] bg-[var(--card)] px-4 py-4 text-[var(--foreground)] shadow-[0_12px_28px_-22px_#07131d70] sm:px-5">
    <div className="flex items-center justify-between gap-4 border-b border-[var(--border)] pb-3">
      <span className="text-sm font-semibold">Working in your database</span>
      <span className="text-xs tabular-nums text-[var(--muted-foreground)]">{seconds}s</span>
    </div>
    <ol className="mt-3 space-y-2" aria-hidden="true">
      {visible.map((step, index) => {
        const current = index === visible.length - 1;
        return <li key={`${step.stage}-${index}`} className={`flex items-start gap-3 text-sm leading-5 ${current ? 'font-medium' : 'text-[var(--muted-foreground)]'}`}>
          {current ? <LoaderCircle size={15} className="mt-0.5 shrink-0 animate-spin text-[var(--primary)]" /> : <Check size={15} className="mt-0.5 shrink-0 text-[var(--muted-foreground)]" />}
          <span>{step.detail}</span>
        </li>;
      })}
    </ol>
    <span role="status" aria-live="polite" className="sr-only">{latest}</span>
  </div>;
}

export default function ChatArea({ onUploadExcel, compact, onExplore }: { onUploadExcel: () => void; compact: boolean; onExplore: () => void }) {
  const { messages, isLoading, progress, table, error, activeId, hasEarlier, loadingEarlier, earlierError } = useSelector((s: RootState) => s.chat);
  const dispatch = useDispatch<AppDispatch>();
  const user = useSelector((s: RootState) => s.auth.user);
  const bottomRef = useRef<HTMLDivElement>(null);
  const latestId = messages.at(-1)?.id;

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'instant' });
  }, [latestId, isLoading, compact]);

  if (compact && !messages.length && !isLoading) return <div className="explorer-state">
    <h2>{table ? 'Ask about ' + table : 'Ask about your data'}</h2>
    <p>{table ? 'This table is selected for your next question.' : 'Open a table on the map to ask about its rows, or ask a question across tables.'}</p>
    {table && <>
      <button onClick={() => dispatch(sendPrompt('Count rows'))}>Count rows</button>
      <button onClick={() => dispatch(sendPrompt('Preview'))}>Preview rows</button>
    </>}
  </div>;

  // Empty state
  if (messages.length === 0 && !isLoading) {
    return (
      <div className="flex min-h-0 flex-1 flex-col items-center overflow-y-auto px-5 py-8 md:py-14">
        <motion.div
          initial={{ opacity: 0, scale: 0.9 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.5 }}
          className="my-auto w-full max-w-2xl text-center"
        >
          <h2 className="text-3xl leading-tight tracking-[-.04em] wrap-anywhere md:text-5xl">
            What do you want to <em className="text-[1.14em] [font-family:var(--type-italic)]">find out</em>{user?.name ? `, ${user.name.split(' ')[0]}` : ''}?
          </h2>
          <p className="mx-auto mt-2 max-w-xl leading-7 text-[var(--muted-foreground)]">
            Ask about your tables, create a new one, or bring in a spreadsheet to explore.
          </p>

          <div className="mt-7 grid gap-3 text-left sm:grid-cols-3">
            {[
              { icon: Database, text: 'Explore tables', action: onExplore },
              { icon: FileSpreadsheet, text: 'Import a spreadsheet', action: onUploadExcel },
              { icon: Sparkles, text: 'Create a tasks table', action: () => dispatch(sendPrompt('Create a tasks table with an id, task description, completion status, due date, and priority')) },
            ].map((suggestion) => (
              <motion.button
                key={suggestion.text}
                type="button"
                onClick={suggestion.action}
                whileHover={{ y: -2 }}
                whileTap={{ scale: 0.97 }}
                className="focus-ring flex items-center gap-3 sm:block sm:min-h-32 border border-[var(--border)] bg-[var(--card)] p-5 text-left text-sm font-medium text-[var(--foreground)] transition-colors hover:border-[var(--primary)]"
              >
                <suggestion.icon size={18} className="sm:mb-3 text-[var(--primary)]" />
                {suggestion.text}
              </motion.button>
            ))}
          </div>
        </motion.div>
      </div>
    );
  }

  return (
    <div className="message-list flex min-h-0 flex-1 flex-col overflow-y-auto px-4 py-6 md:px-8">
      <div className="mx-auto w-full max-w-3xl space-y-4">
        {hasEarlier && <div className="text-center text-sm">
          <button type="button" className="min-h-10 underline" disabled={loadingEarlier || isLoading}
            onClick={() => dispatch(loadEarlier(activeId))}>
            {loadingEarlier ? 'Loading earlier messages…' : earlierError ? 'Retry loading earlier messages' : 'Show earlier messages'}
          </button>
        </div>}
        {messages.map((msg) => {
          if (msg.role === 'user') {
            return <div key={msg.id}>
              {msg.table && <p className="mb-1 truncate text-right text-xs text-[var(--muted-foreground)]">Table · {msg.table}</p>}
              <TextMessage content={msg.content} role="user" />
            </div>;
          }

          // Assistant messages — render based on type
          switch (msg.type) {
            case 'table':
              return (
                <TableMessage
                  key={msg.id}
                  data={msg.response as { columns: string[]; rows: (string | number | null)[][] }}
                  starter={msg.content}
                />
              );
            case 'graph':
              return (
                <GraphMessage
                  key={msg.id}
                  data={msg.response as { x: (string | number)[]; y: number[]; x_label?: string; y_label?: string }}
                  starter={msg.content}
                />
              );
            case 'confirmation':
              return <ConfirmationMessage key={msg.id} data={msg.response as { action: string; table: string; column?: string | null; message: string; details: string; token: string }} />;
            default:
              return (
                <TextMessage
                  key={msg.id}
                  content={typeof msg.response === 'string' ? msg.response : msg.content}
                  role="assistant"
                />
              );
          }
        })}

        {/* Loading state */}
        {isLoading && (
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            className="flex justify-start"
          >
            <QueryActivity steps={progress} />
          </motion.div>
        )}

        {error && <div role="alert" className="text-sm">{error} <button className="underline" onClick={() => dispatch(sendPrompt(messages.at(-1)!.content))}>Try again</button></div>}
        <div ref={bottomRef} />
      </div>
    </div>
  );
}
