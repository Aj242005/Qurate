import { useEffect, useState } from 'react';
import { useDispatch, useSelector } from 'react-redux';
import { Check, Copy, Plus, Users, X } from 'lucide-react';
import { apiFetch, getActiveWorkspaceId, setActiveWorkspaceId } from '@/lib/api';
import { clearMessages, fetchChatHistory } from '@/store/chatSlice';
import type { AppDispatch, RootState } from '@/store/store';
import MemberAccessEditor, { type MemberAccess } from './MemberAccessEditor';

type Member = { user_id: string; email: string; role: 'owner' | 'admin' | 'member'; access?: MemberAccess };
type Workspace = { workspace_id: string; name: string; members: Member[] };
type Envelope<T> = { status: number; data?: T; detail?: string };

export default function WorkspaceSwitcher() {
  const dispatch = useDispatch<AppDispatch>();
  const user = useSelector((s: RootState) => s.auth.user);
  const queryRunning = useSelector((s: RootState) => s.chat.isLoading);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [activeId, setActiveId] = useState(getActiveWorkspaceId());
  const [open, setOpen] = useState(false);
  const [newName, setNewName] = useState('');
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteRole, setInviteRole] = useState<'admin' | 'member'>('member');
  const [inviteLink, setInviteLink] = useState('');
  const [emailSent, setEmailSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [accessMemberId, setAccessMemberId] = useState('');

  useEffect(() => {
    let mounted = true;
    apiFetch<Envelope<Workspace[]>>('/workspaces').then((res) => {
      if (!mounted || !res.ok || !res.data?.data) return;
      setWorkspaces(res.data.data);
      const selected = getActiveWorkspaceId();
      if (selected && !res.data.data.some((item) => item.workspace_id === selected)) {
        setActiveWorkspaceId('');
        setActiveId('');
        dispatch(clearMessages());
        dispatch(fetchChatHistory());
      }
    }).catch(() => { if (mounted) setError('Workspaces could not be loaded.'); });
    return () => { mounted = false; };
  }, [dispatch]);

  const active = workspaces.find((item) => item.workspace_id === activeId);
  const role = active?.members.find((member) => member.user_id === user?.user_id)?.role;
  const accessMember = active?.members.find((member) => member.user_id === accessMemberId);

  function switchWorkspace(id: string) {
    if (queryRunning) return;
    setActiveWorkspaceId(id);
    setActiveId(id);
    setAccessMemberId('');
    setInviteRole('member');
    dispatch(clearMessages());
    dispatch(fetchChatHistory());
  }

  async function createWorkspace(event: React.FormEvent) {
    event.preventDefault();
    if (!newName.trim()) return;
    setBusy(true);
    setError('');
    try {
      const res = await apiFetch<Envelope<Workspace>>('/workspaces', {
        method: 'POST', body: { name: newName.trim() },
      });
      if (!res.ok || !res.data?.data) throw new Error(res.data?.detail || 'Could not create the workspace.');
      setWorkspaces((current) => [...current, res.data.data!]);
      switchWorkspace(res.data.data.workspace_id);
      setNewName('');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not create the workspace.');
    } finally {
      setBusy(false);
    }
  }

  async function invite(event: React.FormEvent) {
    event.preventDefault();
    if (!active) return;
    setBusy(true);
    setError('');
    setInviteLink('');
    setEmailSent(false);
    try {
      const res = await apiFetch<Envelope<{ token: string; emailed: boolean }>>(
        `/workspaces/${active.workspace_id}/invitations`,
        { method: 'POST', body: { email: inviteEmail.trim(), role: inviteRole } },
      );
      if (!res.ok || !res.data?.data?.token) throw new Error(res.data?.detail || 'Could not create the invitation.');
      setInviteLink(`${window.location.origin}/join?token=${encodeURIComponent(res.data.data.token)}`);
      setEmailSent(res.data.data.emailed);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not create the invitation.');
    } finally {
      setBusy(false);
    }
  }

  async function removeMember(member: Member) {
    if (!active || !window.confirm(`Remove ${member.email} from ${active.name}?`)) return;
    setBusy(true);
    setError('');
    try {
      const res = await apiFetch<Envelope<never>>(
        `/workspaces/${active.workspace_id}/members/${member.user_id}`,
        { method: 'DELETE' },
      );
      if (!res.ok || res.data?.status !== 200) throw new Error(res.data?.detail || 'Could not remove this member.');
      setAccessMemberId('');
      setWorkspaces((current) => current.map((item) => item.workspace_id === active.workspace_id
        ? { ...item, members: item.members.filter((entry) => entry.user_id !== member.user_id) }
        : item));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not remove this member.');
    } finally {
      setBusy(false);
    }
  }

  return <>
    <div className="px-3 pb-4 pt-5">
      <label htmlFor="workspace-select" className="mb-2 block text-[10px] font-semibold uppercase tracking-[.16em] text-[var(--muted-foreground)]">Workspace</label>
      <select id="workspace-select" value={activeId} onChange={(event) => switchWorkspace(event.target.value)} disabled={queryRunning} className="focus-ring min-h-11 w-full border border-[var(--border)] bg-[var(--card)] px-3 text-sm font-medium text-[var(--foreground)]">
        <option value="">Personal workspace</option>
        {workspaces.map((item) => <option key={item.workspace_id} value={item.workspace_id}>{item.name}</option>)}
      </select>
      <button type="button" onClick={() => { setError(''); setOpen(true); }} className="focus-ring mt-2 flex min-h-9 w-full items-center gap-2 px-1 text-left text-xs font-medium text-[var(--muted-foreground)] hover:text-[var(--foreground)]"><Users size={15} /> Manage workspaces</button>
    </div>

    {open && <div className="fixed inset-0 z-[80] flex items-center justify-center bg-[#07131dcc] p-4" onMouseDown={(event) => { if (event.target === event.currentTarget) setOpen(false); }}>
      <div role="dialog" aria-modal="true" aria-labelledby="workspace-dialog-title" className="max-h-[90vh] w-full max-w-lg overflow-y-auto border border-[var(--border)] bg-[var(--card)] p-6 text-[var(--foreground)] shadow-2xl md:p-8">
        <div className="flex items-start justify-between gap-4"><div><p className="text-xs font-semibold uppercase tracking-[.16em] text-[var(--muted-foreground)]">Qurate / Teams</p><h2 id="workspace-dialog-title" className="mt-2 text-3xl font-semibold tracking-[-.05em]">Workspaces</h2></div><button type="button" aria-label="Close workspace manager" onClick={() => setOpen(false)} className="focus-ring flex h-10 w-10 items-center justify-center hover:bg-[var(--accent)]"><X size={19} /></button></div>
        <p className="mt-3 text-sm leading-6 text-[var(--muted-foreground)]">Owners assign access to admins and members. Admins can assign members a subset of their own tables and columns. Changes still need confirmation.</p>
        <div className="mt-6 border-t border-[var(--border)] pt-5"><h3 className="text-sm font-semibold">Your workspaces</h3><div className="mt-3 space-y-2">{workspaces.length ? workspaces.map((item) => <button type="button" key={item.workspace_id} onClick={() => switchWorkspace(item.workspace_id)} className="focus-ring flex min-h-12 w-full items-center justify-between border border-[var(--border)] px-3 text-left text-sm hover:bg-[var(--accent)]"><span>{item.name} <small className="ml-2 text-[var(--muted-foreground)]">{item.members.length} member{item.members.length === 1 ? '' : 's'}</small></span>{activeId === item.workspace_id && <Check size={17} />}</button>) : <p className="text-sm text-[var(--muted-foreground)]">No team workspaces yet.</p>}</div></div>
        {active && <div className="mt-6 border-t border-[var(--border)] pt-5"><h3 className="text-sm font-semibold">Members of {active.name}</h3><div className="mt-3 space-y-2">{active.members.map((member) => <div key={member.user_id} className="flex min-h-11 items-center justify-between gap-3 border-b border-[var(--border)] text-sm"><span className="min-w-0 truncate">{member.email} <small className="ml-2 capitalize text-[var(--muted-foreground)]">{member.role}</small></span>{((role === 'owner' && member.role !== 'owner') || (role === 'admin' && member.role === 'member')) && <span className="flex shrink-0 gap-3"><button type="button" onClick={() => setAccessMemberId(member.user_id)} className="focus-ring text-xs font-semibold">Access</button><button type="button" disabled={busy} onClick={() => removeMember(member)} className="focus-ring text-xs font-semibold text-[var(--destructive)] disabled:opacity-50">Remove</button></span>}</div>)}</div></div>}
        {active && accessMember && <MemberAccessEditor key={`${active.workspace_id}:${accessMember.user_id}`} workspaceId={active.workspace_id} member={accessMember} onSaved={(access) => setWorkspaces((current) => current.map((item) => item.workspace_id === active.workspace_id ? { ...item, members: item.members.map((entry) => entry.user_id === accessMember.user_id ? { ...entry, access } : entry) } : item))} />}
        <form onSubmit={createWorkspace} className="mt-6 border-t border-[var(--border)] pt-5"><label htmlFor="workspace-name" className="text-sm font-semibold">Create a team workspace</label><div className="mt-3 flex gap-2"><input id="workspace-name" value={newName} onChange={(event) => setNewName(event.target.value)} minLength={2} maxLength={80} placeholder="e.g. Revenue team" className="focus-ring min-h-11 min-w-0 flex-1 border border-[var(--border)] bg-[var(--background)] px-3 text-sm" /><button type="submit" disabled={busy} className="focus-ring flex min-h-11 items-center gap-2 bg-[var(--primary)] px-4 text-sm font-semibold text-[var(--primary-foreground)] disabled:opacity-50"><Plus size={16} /> Create</button></div></form>
        {active && (role === 'owner' || role === 'admin') && <form onSubmit={invite} className="mt-6 border-t border-[var(--border)] pt-5"><label htmlFor="invite-email" className="text-sm font-semibold">Invite to {active.name}</label><p className="mt-2 text-xs leading-5 text-[var(--muted-foreground)]">The invitation is tied to the email below and expires in seven days. Qurate sends it by email when SMTP is configured.</p><div className="mt-3 flex flex-col gap-2 sm:flex-row"><input id="invite-email" type="email" value={inviteEmail} onChange={(event) => setInviteEmail(event.target.value)} placeholder="colleague@example.com" required className="focus-ring min-h-11 min-w-0 flex-1 border border-[var(--border)] bg-[var(--background)] px-3 text-sm" /><select aria-label="Invitation role" value={inviteRole} onChange={(event) => setInviteRole(event.target.value as 'admin' | 'member')} className="focus-ring min-h-11 border border-[var(--border)] bg-[var(--background)] px-3 text-sm"><option value="member">Member</option>{role === 'owner' && <option value="admin">Admin</option>}</select></div><button type="submit" disabled={busy} className="focus-ring mt-3 min-h-11 bg-[var(--primary)] px-4 text-sm font-semibold text-[var(--primary-foreground)] disabled:opacity-50">Create invitation</button>{inviteLink && <div className="mt-4 border border-[var(--border)] bg-[var(--background)] p-3"><p className="mb-2 text-xs font-medium">{emailSent ? 'Invitation email sent. You can also copy the link.' : 'Email delivery is not configured. Send this link to the invited address.'}</p><p className="break-all text-xs">{inviteLink}</p><button type="button" onClick={() => navigator.clipboard.writeText(inviteLink).catch(() => setError('Copy failed. Select the link above.'))} className="focus-ring mt-2 inline-flex items-center gap-2 text-xs font-semibold"><Copy size={15} /> Copy link</button></div>}</form>}
        {error && <p role="alert" className="mt-4 text-sm text-[var(--destructive)]">{error}</p>}
      </div>
    </div>}
  </>;
}
