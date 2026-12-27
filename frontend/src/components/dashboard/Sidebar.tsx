import { motion, AnimatePresence } from 'motion/react';
import { useDispatch, useSelector } from 'react-redux';
import { useNavigate } from 'react-router';
import {
  MessageSquarePlus, FileSpreadsheet, LogOut,
  PanelLeftClose, Trash2, LayoutDashboard, CreditCard,
} from 'lucide-react';
import type { RootState, AppDispatch } from '@/store/store';
import { logout } from '@/store/authSlice';
import { clearChatHistory, clearMessages } from '@/store/chatSlice';
import { toggleSidebar } from '@/store/uiSlice';
import ThemeToggle from '@/components/ui/ThemeToggle';
import WorkspaceSwitcher from './WorkspaceSwitcher';

interface SidebarProps {
  onUploadExcel: () => void;
  onDashboards: () => void;
  onChat: () => void;
}

export default function Sidebar({ onUploadExcel, onDashboards, onChat }: SidebarProps) {
  const dispatch = useDispatch<AppDispatch>();
  const navigate = useNavigate();
  const sidebarOpen = useSelector((s: RootState) => s.ui.sidebarOpen);
  const user = useSelector((s: RootState) => s.auth.user);

  const handleNewChat = () => {
    dispatch(clearMessages());
    onChat();
  };

  const handleClearHistory = () => {
    if (!window.confirm('Delete your chat history? This cannot be undone.')) return;
    dispatch(clearChatHistory());
    dispatch(clearMessages());
  };

  const handleLogout = () => {
    dispatch(logout());
    navigate('/');
  };

  return (
    <>
      {sidebarOpen && (
        <button
          type="button"
          className="fixed inset-0 z-30 bg-slate-950/35 md:hidden"
          aria-label="Dismiss sidebar"
          onClick={() => dispatch(toggleSidebar())}
        />
      )}
      <AnimatePresence>
        {sidebarOpen && (
          <motion.aside
            initial={{ x: -280, opacity: 0 }}
            animate={{ x: 0, opacity: 1 }}
            exit={{ x: -280, opacity: 0 }}
            transition={{ duration: 0.25, ease: 'easeOut' }}
            className="fixed left-0 top-0 z-40 flex h-full w-72 shrink-0 flex-col border-r border-[var(--border)] bg-[var(--sidebar)] md:relative"
          >
            {/* Logo */}
            <div className="flex items-center justify-between border-b border-[var(--border)] px-5 py-4">
              <button onClick={() => navigate('/')} className="focus-ring flex items-center gap-2 rounded-xl transition-opacity hover:opacity-80">
                <img src="/favicon.svg" alt="" className="h-6 w-6" />
                <span className="text-lg font-semibold tracking-[-.05em]">qurate.</span>
              </button>
              <button
                onClick={() => dispatch(toggleSidebar())}
                className="focus-ring flex h-11 w-11 items-center justify-center rounded-lg text-[var(--muted-foreground)] hover:bg-[var(--accent)] md:h-8 md:w-8"
                aria-label="Collapse sidebar"
              >
                <PanelLeftClose size={14} />
              </button>
            </div>

            <WorkspaceSwitcher />

            {/* Actions */}
            <div className="flex-1 overflow-y-auto px-3 py-4">
              <p className="px-3 pb-4 text-[10px] font-semibold uppercase tracking-[.16em] text-[var(--muted-foreground)]">Analysis</p>
              <button
                onClick={handleNewChat}
                className="focus-ring mb-2 flex w-full items-center gap-2.5 rounded-md bg-[var(--primary)] px-4 py-3 text-sm font-semibold text-[var(--primary-foreground)] transition-colors hover:opacity-90"
              >
                <MessageSquarePlus size={16} /> New Chat
              </button>
              <button type="button" onClick={onDashboards} className="focus-ring flex w-full items-center gap-2.5 rounded-xl px-4 py-2.5 text-sm text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)]"><LayoutDashboard size={16} /> Dashboards</button>

              <div className="mt-6 mb-2 px-2 text-xs font-semibold uppercase tracking-wider text-[var(--muted-foreground)]">
                Your data
              </div>

              <button
                onClick={onUploadExcel}
                className="focus-ring flex w-full items-center gap-2.5 rounded-xl px-4 py-2.5 text-sm text-[var(--muted-foreground)] transition-colors hover:bg-[var(--accent)] hover:text-[var(--foreground)]"
              >
                <FileSpreadsheet size={16} /> Import spreadsheet
              </button>

              <button
                onClick={handleClearHistory}
                className="focus-ring flex w-full items-center gap-2.5 rounded-xl px-4 py-2.5 text-sm text-[var(--muted-foreground)] transition-colors hover:bg-[var(--accent)] hover:text-[var(--foreground)]"
              >
                <Trash2 size={16} /> Clear History
              </button>

            </div>

            {/* Bottom user section */}
            <div className="border-t border-[var(--border)] px-3 py-4">
              <div className="mb-3 flex items-center justify-between px-2">
                <ThemeToggle />
                <button type="button" onClick={() => navigate('/billing')}
                  className="focus-ring flex min-h-11 items-center gap-2 rounded-md px-3 text-sm hover:bg-[var(--accent)]">
                  <CreditCard size={16} /> Billing
                </button>
              </div>
              <div className="flex items-center gap-3 rounded-xl px-3 py-2">
                <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[var(--primary)] text-xs font-bold text-[var(--primary-foreground)]">
                  {user?.name?.[0]?.toUpperCase() || user?.email?.[0]?.toUpperCase() || 'U'}
                </div>
                <div className="flex-1 overflow-hidden">
                  <p className="truncate text-sm font-medium">{user?.name || 'User'}</p>
                  <p className="truncate text-xs text-[var(--muted-foreground)]">{user?.email || ''}</p>
                </div>
                <button
                  onClick={handleLogout}
                  className="focus-ring rounded-lg text-[var(--muted-foreground)] transition-colors hover:text-red-500"
                  title="Logout"
                  aria-label="Log out"
                >
                  <LogOut size={16} />
                </button>
              </div>
            </div>
          </motion.aside>
        )}
      </AnimatePresence>
    </>
  );
}
