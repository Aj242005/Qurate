import { useState } from 'react';
import { motion, useReducedMotion } from 'motion/react';
import { ArrowUpDown, Sparkles } from 'lucide-react';
import { apiSummarizeResult } from '@/lib/api';

interface TableData {
  columns: string[];
  rows: (string | number | null)[][];
}

interface TableMessageProps {
  data: TableData;
  starter?: string;
}

export default function TableMessage({ data, starter }: TableMessageProps) {
  const [sortCol, setSortCol] = useState<number | null>(null);
  const [sortAsc, setSortAsc] = useState(true);
  const [summary, setSummary] = useState('');
  const [summarizing, setSummarizing] = useState(false);
  const reduceMotion = useReducedMotion();
  const summarize = async () => {
    if (summarizing) return;
    setSummarizing(true);
    try {
      const result = await apiSummarizeResult('table', starter || '', { columns: data.columns, rows: data.rows.slice(0, 100) });
      setSummary(result.data.anotherValid?.summary || result.data.detail || 'I could not summarize this table. Please try again.');
    } catch {
      setSummary('I could not summarize this table. Please try again.');
    } finally {
      setSummarizing(false);
    }
  };

  // Defensive: if data is missing or malformed, render as text
  if (!data || !Array.isArray(data.columns) || !Array.isArray(data.rows)) {
    return (
      <div className="flex justify-start">
        <div className="w-full min-w-0 rounded-2xl rounded-tl-md border border-[var(--border)] bg-[var(--card)] p-4">
          <span className="text-sm text-[var(--muted-foreground)]">
            {data ? JSON.stringify(data) : 'No table data available'}
          </span>
        </div>
      </div>
    );
  }

  const { columns, rows } = data;

  const handleSort = (colIndex: number) => {
    if (sortCol === colIndex) {
      setSortAsc(!sortAsc);
    } else {
      setSortCol(colIndex);
      setSortAsc(true);
    }
  };

  const sortedRows = [...rows].sort((a, b) => {
    if (sortCol === null) return 0;
    const aVal = a[sortCol];
    const bVal = b[sortCol];
    if (aVal === null || aVal === undefined) return 1;
    if (bVal === null || bVal === undefined) return -1;
    if (typeof aVal === 'number' && typeof bVal === 'number') {
      return sortAsc ? aVal - bVal : bVal - aVal;
    }
    return sortAsc
      ? String(aVal).localeCompare(String(bVal))
      : String(bVal).localeCompare(String(aVal));
  });

  return (
    <motion.div
      initial={reduceMotion ? false : { opacity: 0.6, clipPath: 'inset(0 0 100% 0 round 16px)' }}
      animate={reduceMotion ? { opacity: 1 } : { opacity: 1, clipPath: 'inset(0 0 0% 0 round 16px)' }}
      transition={{ duration: reduceMotion ? 0.15 : 0.35, ease: 'easeOut' }}
      className="flex justify-start"
    >
      <div className="w-full min-w-0 rounded-2xl rounded-tl-md border border-[var(--border)] bg-[var(--card)] p-4">
        <div className="mb-2 flex items-center justify-between">
          <span className="text-xs font-semibold text-[var(--primary)]">Table result</span>
          <span className="text-xs text-[var(--muted-foreground)]">{rows.length} {rows.length === 1 ? 'row' : 'rows'}</span>
        </div>
        {starter && <p className="mb-3 text-sm text-[var(--muted-foreground)]">{starter}</p>}
        <button onClick={summarize} disabled={summarizing} className="focus-ring mb-3 inline-flex min-h-11 items-center gap-2 rounded-lg px-2 text-sm font-medium text-[var(--primary)] disabled:cursor-wait disabled:opacity-50" aria-label="Summarize this table">
          <Sparkles size={14} /> {summarizing ? 'Summarizing…' : 'Summarize this table'}
        </button>
        {summary && <p className="mb-3 rounded-xl bg-[var(--accent)]/50 p-3 text-sm" aria-live="polite">{summary}</p>}

        <div className="overflow-x-auto rounded-xl border border-[var(--border)]">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-[var(--border)] bg-[var(--accent)]/50">
                {columns.map((col, i) => (
                  <th key={i} scope="col" aria-sort={sortCol === i ? (sortAsc ? 'ascending' : 'descending') : 'none'}>
                    <button
                      type="button"
                      onClick={() => handleSort(i)}
                      className="focus-ring flex min-h-11 items-center gap-1.5 whitespace-nowrap px-4 py-2.5 text-left font-semibold text-[var(--foreground)] transition-colors hover:text-[var(--primary)]"
                    >
                      {col}
                      <ArrowUpDown size={12} aria-hidden="true" className="text-[var(--muted-foreground)]" />
                    </button>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {sortedRows.map((row, ri) => (
                <tr
                  key={ri}
                  className={`border-b border-[var(--border)]/50 transition-colors hover:bg-[var(--accent)]/30 ${
                    ri % 2 === 0 ? '' : 'bg-[var(--accent)]/20'
                  }`}
                >
                  {row.map((cell, ci) => (
                    <td key={ci} className="whitespace-nowrap px-4 py-2 text-[var(--muted-foreground)]">
                      {cell !== null && cell !== undefined ? String(cell) : '-'}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </motion.div>
  );
}
