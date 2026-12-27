import { useState, useEffect, lazy, Suspense } from 'react';
import { useDispatch, useSelector } from 'react-redux';
import { MessageSquare, PanelLeft, PanelRight, Table2, X } from 'lucide-react';
import Sidebar from '@/components/dashboard/Sidebar';
import ChatArea from '@/components/dashboard/ChatArea';
import ChatInput from '@/components/dashboard/ChatInput';
import SavedDashboards from '@/components/dashboard/SavedDashboards';
import ExcelUpload from '@/components/dashboard/ExcelUpload';
import { openChat, selectTable } from '@/store/chatSlice';
import { setSidebarOpen, toggleSidebar } from '@/store/uiSlice';
import type { RootState, AppDispatch } from '@/store/store';
import './workspace.css';

const TableExplorer = lazy(() => import('@/components/dashboard/TableExplorer'));

export default function Dashboard() {
  const [excelModalOpen, setExcelModalOpen] = useState(false);
  const [view, setView] = useState<'chat' | 'dashboards' | 'tables'>('chat');
  const [chatOpen, setChatOpen] = useState(false);
  const dispatch = useDispatch<AppDispatch>();
  const sidebarOpen = useSelector((s: RootState) => s.ui.sidebarOpen);
  const { threads, activeId, historyRequest, historyError, table, saveError } = useSelector((s: RootState) => s.chat);
  const title = threads.find(t => t.id === activeId)?.title || 'New chat';
  const exploring = view === 'tables';

  const closeOnMobile = () => {
    if (!window.matchMedia('(min-width: 768px)').matches) dispatch(setSidebarOpen(false));
  };
  const go = (target: typeof view) => {
    closeOnMobile();
    if (target === 'tables') setChatOpen(window.matchMedia('(min-width: 1120px)').matches);
    else dispatch(selectTable(undefined));
    setView(target);
  };
  const upload = () => { closeOnMobile(); setExcelModalOpen(true); };

  useEffect(() => {
    function reset() {
      setView('chat');
      setExcelModalOpen(false);
      dispatch(openChat());
    }
    reset();
    const mobile = window.matchMedia('(max-width: 767px)');
    const closeDrawer = () => { if (mobile.matches) dispatch(setSidebarOpen(false)); };
    const syncTabs = (event: StorageEvent) => {
      if (event.key === 'qurate_active_workspace' || event.key === 'qurate_user') window.location.reload();
    };
    window.addEventListener('storage', syncTabs);
    mobile.addEventListener('change', closeDrawer);
    window.addEventListener('qurate:workspace-changed', reset);
    return () => {
      mobile.removeEventListener('change', closeDrawer);
      window.removeEventListener('storage', syncTabs);
      window.removeEventListener('qurate:workspace-changed', reset);
    };
  }, [dispatch]);

  return (
    <div className="workspace-shell flex h-dvh bg-[var(--background)]">
      <Sidebar onUploadExcel={upload} onDashboards={() => go('dashboards')} onTables={() => go('tables')}
        onChat={() => go('chat')} view={view} />
      <main className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <header className="work-bar">
          {!sidebarOpen && <button onClick={() => dispatch(toggleSidebar())} aria-label="Open sidebar"><PanelLeft size={18}/></button>}
          <h1>{exploring ? 'Tables' : view === 'dashboards' ? 'Dashboards' : !historyRequest ? title : 'Chat'}</h1>
          {view === 'chat' && <button onClick={() => go('tables')}><Table2 size={16}/>Explore tables</button>}
          {view === 'dashboards' && <button onClick={() => go('chat')}><MessageSquare size={16}/>Back to chat</button>}
          {exploring && <>
            <button aria-pressed={chatOpen} onClick={() => setChatOpen(v => !v)}><PanelRight size={16}/>{chatOpen ? 'Hide chat' : 'Show chat'}</button>
            <button onClick={() => go('chat')} aria-label="Close tables" title="Back to full chat"><X size={17}/></button>
          </>}
        </header>
        {view === 'dashboards' ? <SavedDashboards /> :
          <div className="work-body" data-exploring={exploring} data-chat={chatOpen}>
            {exploring && <Suspense fallback={<div className="m-auto">Loading explorer…</div>}><TableExplorer upload={upload} showChat={() => setChatOpen(true)} /></Suspense>}
            <section className="chat-panel" aria-label="Conversation">
              {exploring && <div className="chat-title"><MessageSquare size={15}/><strong>{title}</strong>
                <button onClick={() => go('chat')}>Full chat</button></div>}
              {historyError ? <div className="explorer-state" role="alert">Could not open your chats.
                <button onClick={() => dispatch(openChat(activeId || undefined))}>Try again</button></div> :
                historyRequest ? <div className="m-auto text-sm" role="status">Opening chats…</div> : <>
                  <ChatArea onUploadExcel={upload} compact={exploring} onExplore={() => go('tables')} />
                  {saveError && <p role="alert" className="p-2 text-sm">The last answer could not be saved. Copy it before switching chats.</p>}
                  {table && <div className="chat-source"><Table2 size={14}/><span>Asking about <strong>{table}</strong></span>
                    <button aria-label="Clear table context" onClick={() => dispatch(selectTable(undefined))}><X size={15}/></button></div>}
                  <ChatInput key={activeId} onUploadExcel={upload} />
                </>}
            </section>
          </div>}
      </main>
      <ExcelUpload isOpen={excelModalOpen} onClose={() => setExcelModalOpen(false)} />
    </div>
  );
}
