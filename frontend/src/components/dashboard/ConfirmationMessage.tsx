import { useSelector } from 'react-redux';
import type { RootState } from '@/store/store';
import { useState } from 'react';
import { AlertTriangle } from 'lucide-react';
import { apiConfirmOperation, apiRequestOperationCode } from '@/lib/api';

interface ConfirmationData {
  action: string;
  table: string;
  column?: string | null;
  message: string;
  details: string;
  token: string;
  requires_code?: boolean;
}

export default function ConfirmationMessage({ data }: { data: ConfirmationData }) {
  const chatId = useSelector((s: RootState) => s.chat.activeId);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [finished, setFinished] = useState(false);
  const [codeRequested, setCodeRequested] = useState(false);
  const [code, setCode] = useState('');

  const requestCode = async () => {
    setBusy(true);
    try {
      const result = await apiRequestOperationCode(chatId, data.token);
      setNotice(result.data.message);
      setCodeRequested(result.data.status === 200);
    } catch {
      setNotice('Could not send the approval code. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  const confirm = async () => {
    setBusy(true);
    try {
      const result = await apiConfirmOperation(chatId, data.token, data.requires_code ? code : undefined);
      setNotice(result.data.status === 200
        ? result.data.data?.response || result.data.message
        : result.data.message);
      setFinished(result.data.status === 200);
      if (result.data.status === 200) window.dispatchEvent(new Event('qurate:data-changed'));
      if (result.data.status !== 200) setCode('');
    } catch {
      setNotice('Could not confirm this change. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex justify-start">
      <div className="max-w-[94%] rounded-2xl rounded-tl-md border border-amber-500/30 bg-[var(--card)] p-4">
        <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-amber-600">
          <AlertTriangle size={16} /> Please confirm this change
        </div>
        <p className="mb-3 text-sm text-[var(--foreground)]">{data.message}</p>
        <details className="mb-3 text-xs text-[var(--muted-foreground)]">
          <summary className="cursor-pointer">Review the exact change</summary>
          <pre className="mt-2 max-w-full overflow-x-auto rounded-lg bg-[var(--accent)]/50 p-2">{data.details}</pre>
        </details>
        {data.requires_code && <p className="mb-3 text-xs text-[var(--muted-foreground)]">Deleting a table or all its rows requires a code from the workspace owner's email.</p>}
        {notice && <p role="status" className="mb-3 text-sm text-[var(--muted-foreground)]">{notice}</p>}
        {!finished && (data.requires_code && !codeRequested ? (
          <button type="button" onClick={requestCode} disabled={busy} className="rounded-lg bg-[var(--primary)] px-3 py-2 text-sm font-semibold text-[var(--primary-foreground)] disabled:opacity-50">{busy ? 'Sending code…' : 'Email approval code'}</button>
        ) : (
          <div className="flex flex-wrap items-end gap-3">
          {data.requires_code && <label className="grid gap-1 text-xs font-semibold">Six-digit code<input inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={event => setCode(event.target.value.replace(/\D/g, '').slice(0, 6))} className="min-h-10 w-40 rounded-md border border-[var(--border)] bg-[var(--background)] px-3 text-base" /></label>}
          <button
            onClick={confirm}
            disabled={busy || (data.requires_code && code.length !== 6)}
            className="rounded-lg bg-[var(--primary)] px-3 py-2 text-sm font-semibold text-[var(--primary-foreground)] disabled:opacity-50"
          >
            {busy ? 'Applying…' : 'Confirm change'}
          </button>
          </div>
        ))}
      </div>
    </div>
  );
}
