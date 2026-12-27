import { motion, AnimatePresence } from 'motion/react';
import { useDispatch, useSelector } from 'react-redux';
import { useNavigate } from 'react-router';
import {
  MessageSquarePlus, FileSpreadsheet, LogOut,
  PanelLeftClose, Table2, LayoutDashboard, CreditCard,
} from 'lucide-react';
import type { RootState, AppDispatch } from '@/store/store';
import { logout } from '@/store/authSlice';
import { newChatId, startChat } from '@/store/chatSlice';
import { toggleSidebar } from '@/store/uiSlice';
import ThemeToggle from '@/components/ui/ThemeToggle';
import Threads from './Threads';
import WorkspaceSwitcher from './WorkspaceSwitcher';

interface SidebarProps {
  onUploadExcel: () => void;
  onDashboards: () => void;
  onTables: () => void;
  view: string;
  onChat: () => void;
}

export default function Sidebar({ onUploadExcel, onDashboards, onTables, view, onChat }: SidebarProps) {
  const dispatch = useDispatch<AppDispatch>();
  const navigate = useNavigate();
  const sidebarOpen = useSelector((s: RootState) => s.ui.sidebarOpen);
  const user = useSelector((s: RootState) => s.auth.user);

  const { isLoading, historyRequest } = useSelector((s: RootState) => s.chat);
  const handleNewChat = () => {
    dispatch(startChat(newChatId()));
    onChat();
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
            className="fixed left-0 top-0 z-40 workspace-nav flex h-full w-64 shrink-0 flex-col border-r border-[var(--border)] bg-[var(--sidebar)] md:relative"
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

              <button
                onClick={handleNewChat} disabled={isLoading || !!historyRequest}
                className="focus-ring mb-2 flex w-full items-center gap-2.5 rounded-md bg-[var(--primary)] px-4 py-3 text-sm font-semibold text-[var(--primary-foreground)] transition-colors hover:opacity-90"
              >
                <MessageSquarePlus size={16} /> New Chat
              </button>
              <button type="button" className="nav-link" aria-pressed={view === 'tables'} onClick={onTables}><Table2 size={16}/>Tables</button>
              <button type="button" className="nav-link" aria-pressed={view === 'dashboards'} onClick={onDashboards}><LayoutDashboard size={16} />Dashboards</button>
              <button type="button" className="nav-link" onClick={onUploadExcel}><FileSpreadsheet size={16} />Import spreadsheet</button>
              <Threads onChat={onChat} />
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
