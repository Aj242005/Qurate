import { useState } from 'react';
import { AlertTriangle } from 'lucide-react';
import { apiConfirmOperation } from '@/lib/api';

interface ConfirmationData {
  action: string;
  table: string;
  column?: string | null;
  message: string;
  details: string;
  token: string;
}

export default function ConfirmationMessage({ data }: { data: ConfirmationData }) {
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');

  const confirm = async () => {
    setBusy(true);
    try {
      const result = await apiConfirmOperation(data.token);
      setNotice(result.data.status === 200
        ? result.data.data?.response || result.data.message
        : result.data.message);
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
        <p className="mb-4 text-xs text-[var(--muted-foreground)]">This change cannot be undone.</p>
        {notice ? (
          <p className="text-sm text-[var(--muted-foreground)]">{notice}</p>
        ) : (
          <button
            onClick={confirm}
            disabled={busy}
            className="rounded-lg bg-amber-600 px-3 py-2 text-sm font-semibold text-white disabled:opacity-50"
          >
            {busy ? 'Applying…' : 'Confirm change'}
          </button>
        )}
      </div>
    </div>
  );
}
