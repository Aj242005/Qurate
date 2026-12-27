import { useState, useEffect } from 'react';
import { useDispatch, useSelector } from 'react-redux';
import { PanelLeft } from 'lucide-react';
import Sidebar from '@/components/dashboard/Sidebar';
import ChatArea from '@/components/dashboard/ChatArea';
import ChatInput from '@/components/dashboard/ChatInput';
import SavedDashboards from '@/components/dashboard/SavedDashboards';
import ExcelUpload from '@/components/dashboard/ExcelUpload';
import { fetchChatHistory } from '@/store/chatSlice';
import { setSidebarOpen, toggleSidebar } from '@/store/uiSlice';
import type { RootState, AppDispatch } from '@/store/store';

export default function Dashboard() {
  const [excelModalOpen, setExcelModalOpen] = useState(false);
  const [view, setView] = useState<'chat' | 'dashboards'>('chat');
  const dispatch = useDispatch<AppDispatch>();
  const sidebarOpen = useSelector((s: RootState) => s.ui.sidebarOpen);

  const closeOnMobile = () => {
    if (!window.matchMedia('(min-width: 768px)').matches) dispatch(setSidebarOpen(false));
  };

  useEffect(() => {
    dispatch(fetchChatHistory());
  }, [dispatch]);

  useEffect(() => {
    const resetView = () => setView('chat');
    window.addEventListener('qurate:workspace-changed', resetView);
    return () => window.removeEventListener('qurate:workspace-changed', resetView);
  }, []);

  return (
    <div className="flex h-dvh bg-[var(--background)]">
      <Sidebar
        onUploadExcel={() => { closeOnMobile(); setExcelModalOpen(true); }}
        onDashboards={() => { closeOnMobile(); setView('dashboards'); }}
        onChat={() => { closeOnMobile(); setView('chat'); }}
      />

      {/* Main content */}
      <div className="flex flex-1 flex-col overflow-hidden">
        {/* Top bar when sidebar is closed */}
        {!sidebarOpen && (
          <div className="flex items-center border-b border-[var(--border)] px-4 py-3">
            <button
              onClick={() => dispatch(toggleSidebar())}
              className="focus-ring flex h-10 w-10 items-center justify-center rounded-xl text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)]"
              aria-label="Open sidebar"
            >
              <PanelLeft size={18} />
            </button>
            <div className="ml-3 flex items-center gap-2">
              <img src="/favicon.svg" alt="" className="h-5 w-5 " />
              <span className="text-lg font-bold tracking-[-.04em]">qurate.</span>
            </div>
          </div>
        )}

        {view === 'dashboards' ? <SavedDashboards /> : <><ChatArea onUploadExcel={() => setExcelModalOpen(true)} /><ChatInput onUploadExcel={() => setExcelModalOpen(true)} /></>}
      </div>

      {/* Excel upload modal */}
      <ExcelUpload
        isOpen={excelModalOpen}
        onClose={() => setExcelModalOpen(false)}
      />
    </div>
  );
}
