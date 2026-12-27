import { useEffect, useState } from 'react';
import { apiFetch } from '@/lib/api';

export type MemberAccess = Record<string, string[]>;

type Props = {
  workspaceId: string;
  member: { user_id: string; email: string; access?: MemberAccess };
  onSaved: (access: MemberAccess) => void;
};

export default function MemberAccessEditor({ workspaceId, member, onSaved }: Props) {
  const [available, setAvailable] = useState<MemberAccess | null>(null);
  const [selected, setSelected] = useState<MemberAccess>(member.access || {});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    let mounted = true;
    apiFetch<{ data?: MemberAccess; detail?: string }>(`/workspaces/${workspaceId}/access-options`)
      .then((res) => {
        if (!mounted) return;
        if (!res.ok || !res.data?.data) throw new Error(res.data?.detail || 'Could not load tables.');
        setAvailable(res.data.data);
      })
      .catch((cause) => { if (mounted) setError(cause instanceof Error ? cause.message : 'Could not load tables.'); });
    return () => { mounted = false; };
  }, [workspaceId]);

  function toggleTable(table: string, columns: string[]) {
    setSelected((current) => {
      const next = { ...current };
      if (next[table]) delete next[table];
      else next[table] = columns;
      return next;
    });
    setSaved(false);
  }

  function toggleColumn(table: string, column: string) {
    setSelected((current) => {
      const chosen = current[table] || [];
      const updated = chosen.includes(column) ? chosen.filter((item) => item !== column) : [...chosen, column];
      const next = { ...current };
      if (updated.length) next[table] = updated;
      else delete next[table];
      return next;
    });
    setSaved(false);
  }

  async function save() {
    setBusy(true);
    setError('');
    try {
      const res = await apiFetch<{ status?: number; detail?: string; data?: { access: MemberAccess } }>(
        `/workspaces/${workspaceId}/members/${member.user_id}/access`,
        { method: 'PUT', body: { tables: selected } },
      );
      if (!res.ok || res.data?.status !== 200 || !res.data.data) throw new Error(res.data?.detail || 'Could not save access.');
      onSaved(res.data.data.access);
      setSaved(true);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not save access.');
    } finally {
      setBusy(false);
    }
  }

  return <section className="mt-5 border-t border-[var(--border)] pt-5" aria-label={`Access for ${member.email}`}>
    <h3 className="text-sm font-semibold">Access for {member.email}</h3>
    <p className="mt-1 text-xs leading-5 text-[var(--muted-foreground)]">Only selected tables and columns appear as views in this person’s workspace. They can read and change rows through those views.</p>
    {available === null && !error && <p className="mt-4 text-sm text-[var(--muted-foreground)]">Loading available tables…</p>}
    {available && !Object.keys(available).length && <p className="mt-4 text-sm text-[var(--muted-foreground)]">No tables are available to assign.</p>}
    {available && <div className="mt-4 max-h-64 space-y-4 overflow-y-auto border border-[var(--border)] p-3">
      {Object.entries(available).map(([table, columns]) => <div key={table}>
        <label className="flex min-h-9 items-center gap-2 text-sm font-semibold"><input type="checkbox" checked={Boolean(selected[table]?.length)} onChange={() => toggleTable(table, columns)} /> {table}</label>
        <div className="ml-6 grid grid-cols-2 gap-x-3 gap-y-1 sm:grid-cols-3">{columns.map((column) => <label key={column} className="flex min-h-8 items-center gap-2 break-all text-xs text-[var(--muted-foreground)]"><input type="checkbox" checked={selected[table]?.includes(column) || false} onChange={() => toggleColumn(table, column)} /> {column}</label>)}</div>
      </div>)}
    </div>}
    {error && <p role="alert" className="mt-3 text-sm text-[var(--destructive)]">{error}</p>}
    <div className="mt-4 flex items-center gap-3"><button type="button" onClick={save} disabled={busy || available === null} className="focus-ring min-h-10 bg-[var(--primary)] px-4 text-sm font-semibold text-[var(--primary-foreground)] disabled:opacity-50">{busy ? 'Saving…' : 'Save access'}</button>{saved && <span className="text-xs text-[var(--muted-foreground)]">Access updated</span>}</div>
  </section>;
}
