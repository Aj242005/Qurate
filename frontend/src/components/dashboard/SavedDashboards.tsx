import { useEffect, useState } from 'react';
import { BarChart3, RefreshCw } from 'lucide-react';
import { apiGetDashboard, apiListDashboards, type SavedDashboard, type SavedDashboardResult } from '@/lib/api';
import GraphMessage from './GraphMessage';
import TableMessage from './TableMessage';

export default function SavedDashboards() {
  const [items, setItems] = useState<SavedDashboard[]>([]);
  const [active, setActive] = useState<SavedDashboardResult | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiListDashboards().then(result => {
      if (result.data.status === 200) setItems(result.data.data);
      else setError('Could not load dashboards.');
    }).catch(() => setError('Could not load dashboards.'));
  }, []);

  const open = async (id: string) => {
    setBusy(true);
    setError('');
    try {
      const result = await apiGetDashboard(id);
      if (result.data.status === 200 && result.data.data) setActive(result.data.data);
      else setError(result.data.message || 'Could not refresh this dashboard.');
    } catch {
      setError('Could not refresh this dashboard.');
    } finally {
      setBusy(false);
    }
  };

  return <main className="flex-1 overflow-y-auto px-6 py-10 md:px-12">
    <div className="mx-auto max-w-5xl">
      <h1 className="text-3xl font-semibold tracking-tight">Dashboards</h1>
      <p className="mt-2 text-sm text-[var(--muted-foreground)]">Ask Qurate to “create a dashboard of sales by quarter.” Each saved view runs against your current workspace permissions and data.</p>
      {error && <p role="alert" className="mt-6 text-sm text-[var(--destructive)]">{error}</p>}
      {items.length === 0 && !error ? <p className="mt-10 border-t border-[var(--border)] pt-6 text-[var(--muted-foreground)]">No dashboards yet. Create one from the chat with a prompt.</p> :
        <div className="mt-8 flex flex-wrap gap-2">{items.map(item => <button key={item.dashboard_id} type="button" onClick={() => open(item.dashboard_id)} disabled={busy} className="focus-ring inline-flex min-h-11 items-center gap-2 rounded-lg border border-[var(--border)] bg-[var(--card)] px-4 text-sm font-medium hover:bg-[var(--accent)] disabled:opacity-50"><BarChart3 size={16} />{item.title}</button>)}</div>}
      {active && <section className="mt-10" aria-label={active.title}>
        <div className="mb-5 flex items-center justify-between gap-4"><h2 className="text-xl font-semibold">{active.title}</h2><button type="button" onClick={() => open(active.dashboard_id)} disabled={busy} className="focus-ring inline-flex min-h-10 items-center gap-2 text-sm font-medium"><RefreshCw size={15} />Refresh data</button></div>
        {active.type === 'graph' ? <GraphMessage data={active.response as { x: (string | number)[]; y: number[]; x_label?: string; y_label?: string }} /> : <TableMessage data={active.response as { columns: string[]; rows: (string | number | null)[][] }} />}
      </section>}
    </div>
  </main>;
}
