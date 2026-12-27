import { useState } from 'react';
import { useSelector } from 'react-redux';
import { Link, useNavigate, useSearchParams } from 'react-router';
import { ArrowRight, Users } from 'lucide-react';
import { apiFetch, setActiveWorkspaceId } from '@/lib/api';
import type { RootState } from '@/store/store';

export default function JoinWorkspace() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const authenticated = useSelector((state: RootState) => state.auth.isAuthenticated);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const token = params.get('token') || '';
  const next = encodeURIComponent(`/join?token=${encodeURIComponent(token)}`);

  async function accept() {
    if (!token || busy) return;
    setBusy(true);
    setError('');
    try {
      const res = await apiFetch<{ status: number; data?: { workspace_id: string }; detail?: string }>(
        '/invitations/accept', { method: 'POST', body: { token } },
      );
      if (!res.ok || !res.data?.data?.workspace_id) throw new Error(res.data?.detail || 'This invitation could not be accepted.');
      setActiveWorkspaceId(res.data.data.workspace_id);
      navigate('/dashboard', { replace: true });
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'This invitation could not be accepted.');
    } finally {
      setBusy(false);
    }
  }

  return <main className="flex min-h-screen items-center justify-center bg-[var(--background)] px-6 py-20 text-[var(--foreground)]"><div className="w-full max-w-lg border-t-4 border-[var(--primary)] bg-[var(--card)] p-8 shadow-sm md:p-12"><Link to="/" className="text-lg font-semibold tracking-[-.05em]">qurate.</Link><Users size={31} className="mt-14 text-[var(--ring)]" /><h1 className="mt-6 text-4xl font-semibold tracking-[-.04em]">Join a <em className="font-normal [font-family:var(--type-italic)]">workspace</em></h1>{!token ? <p className="mt-5 text-[var(--muted-foreground)]">This invitation link is missing its token. Ask your teammate for a new link.</p> : <><p className="mt-5 leading-7 text-[var(--muted-foreground)]">This invitation is tied to your email address. Sign in or create an account with that address to join.</p>{authenticated ? <button type="button" disabled={busy} onClick={accept} className="mt-8 inline-flex min-h-12 items-center gap-3 bg-[var(--primary)] px-5 font-semibold text-[var(--primary-foreground)] disabled:opacity-50">{busy ? 'Joining…' : 'Accept invitation'} <ArrowRight size={18} /></button> : <div className="mt-8 flex flex-wrap gap-3"><Link to={`/login?next=${next}`} className="inline-flex min-h-12 items-center bg-[var(--primary)] px-5 font-semibold text-[var(--primary-foreground)]">Sign in</Link><Link to={`/signup?next=${next}`} className="inline-flex min-h-12 items-center border border-[var(--primary)] px-5 font-semibold">Create account</Link></div>}</>}{error && <p role="alert" className="mt-5 text-sm text-[var(--destructive)]">{error}</p>}</div></main>;
}
