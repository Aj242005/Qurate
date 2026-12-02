import { useEffect, useRef } from 'react';
import { useDispatch, useSelector } from 'react-redux';
import { motion } from 'motion/react';
import { Database, FileSpreadsheet, Sparkles } from 'lucide-react';
import type { RootState } from '@/store/store';
import type { AppDispatch } from '@/store/store';
import { sendPrompt } from '@/store/chatSlice';
import TextMessage from './TextMessage';
import TableMessage from './TableMessage';
import GraphMessage from './GraphMessage';
import ConfirmationMessage from './ConfirmationMessage';
import LoadingShimmer from '@/components/ui/LoadingShimmer';

export default function ChatArea({ onUploadExcel }: { onUploadExcel: () => void }) {
  const { messages, isLoading, progress } = useSelector((s: RootState) => s.chat);
  const dispatch = useDispatch<AppDispatch>();
  const user = useSelector((s: RootState) => s.auth.user);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading]);

  // Empty state
  if (messages.length === 0 && !isLoading) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center px-6 py-14">
        <motion.div
          initial={{ opacity: 0, scale: 0.9 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.5 }}
          className="w-full max-w-2xl text-center"
        >
          <div className="mb-4 text-xs font-semibold uppercase tracking-[.18em] text-[var(--muted-foreground)]">Your workspace / Ready</div>
          <h2 className="text-4xl font-semibold leading-tight tracking-[-0.055em] md:text-5xl">
            What do you want to find out{user?.name ? `, ${user.name.split(' ')[0]}` : ''}?
          </h2>
          <p className="mx-auto mt-2 max-w-xl leading-7 text-[var(--muted-foreground)]">
            Ask about your tables, create a new one, or bring in a spreadsheet to explore.
          </p>

          <div className="mt-10 grid gap-3 text-left sm:grid-cols-3">
            {[
              { icon: Database, text: 'Show my tables', action: () => dispatch(sendPrompt('Show all tables in my database')) },
              { icon: FileSpreadsheet, text: 'Import a spreadsheet', action: onUploadExcel },
              { icon: Sparkles, text: 'Create a tasks table', action: () => dispatch(sendPrompt('Create a tasks table with an id, task description, completion status, due date, and priority')) },
            ].map((suggestion) => (
              <motion.button
                key={suggestion.text}
                type="button"
                onClick={suggestion.action}
                whileHover={{ y: -2 }}
                whileTap={{ scale: 0.97 }}
                className="focus-ring min-h-36 border border-[var(--border)] bg-[var(--card)] p-5 text-left text-sm font-medium text-[var(--foreground)] transition-colors hover:border-[var(--primary)]"
              >
                <suggestion.icon size={18} className="mb-3 text-[var(--primary)]" />
                {suggestion.text}
              </motion.button>
            ))}
          </div>
        </motion.div>
      </div>
    );
  }

  return (
    <div className="flex flex-1 flex-col overflow-y-auto px-4 py-6 md:px-8">
      <div className="mx-auto w-full max-w-3xl space-y-4">
        {messages.map((msg) => {
          if (msg.role === 'user') {
            return <TextMessage key={msg.id} content={msg.content} role="user" />;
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
            <div className="glass max-w-[80%] rounded-2xl rounded-tl-md px-4 py-4">
              <p className="mb-3 text-xs text-[var(--muted-foreground)]">{progress || 'Working on your request…'}</p>
              <LoadingShimmer lines={3} />
            </div>
          </motion.div>
        )}

        <div ref={bottomRef} />
      </div>
    </div>
  );
}
