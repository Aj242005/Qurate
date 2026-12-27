import { useId, useState } from 'react';
import { motion, useReducedMotion } from 'motion/react';
import { Sparkles } from 'lucide-react';
import { apiSummarizeResult } from '@/lib/api';
import {
  ResponsiveContainer, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
} from 'recharts';

interface GraphData {
  x: (string | number)[];
  y: number[];
  x_label?: string;
  y_label?: string;
}

export default function GraphMessage({ data, starter }: { data: GraphData; starter?: string }) {
  const [summary, setSummary] = useState('');
  const [summarizing, setSummarizing] = useState(false);
  const reduceMotion = useReducedMotion();
  const gradientId = useId();
  const summarize = async () => {
    if (summarizing) return;
    setSummarizing(true);
    try {
      const result = await apiSummarizeResult('graph', starter || '', data);
      setSummary(result.data.anotherValid?.summary || result.data.detail || 'I could not summarize this graph. Please try again.');
    } catch {
      setSummary('I could not summarize this graph. Please try again.');
    } finally {
      setSummarizing(false);
    }
  };
  // Defensive: if data is missing or malformed, render as text
  if (!data || !Array.isArray(data.x) || !Array.isArray(data.y)) {
    return (
      <div className="flex justify-start">
        <div className="w-full min-w-0 wrap-anywhere rounded-2xl rounded-tl-md border border-[var(--border)] bg-[var(--card)] p-4">
          <span className="text-sm text-[var(--muted-foreground)]">
            {data ? JSON.stringify(data) : 'No graph data available'}
          </span>
        </div>
      </div>
    );
  }

  const chartData = data.x.map((xVal, i) => ({ x: xVal, y: data.y[i] ?? 0 }));

  return (
    <motion.div
      initial={reduceMotion ? false : { opacity: 0.6, clipPath: 'inset(0 0 100% 0 round 16px)' }}
      animate={reduceMotion ? { opacity: 1 } : { opacity: 1, clipPath: 'inset(0 0 0% 0 round 16px)' }}
      transition={{ duration: reduceMotion ? 0.15 : 0.35, ease: 'easeOut' }}
      className="flex justify-start"
    >
      <div className="w-full min-w-0 wrap-anywhere rounded-2xl rounded-tl-md border border-[var(--border)] bg-[var(--card)] p-4">
        <div className="mb-3 flex items-center justify-between">
          <span className="text-xs font-semibold text-[var(--primary)]">Graph result</span>
          <span className="text-xs text-[var(--muted-foreground)]">{data.x.length} points</span>
        </div>
        {starter && <p className="mb-3 text-sm text-[var(--muted-foreground)]">{starter}</p>}
        <button onClick={summarize} disabled={summarizing} className="focus-ring mb-3 inline-flex min-h-11 items-center gap-2 rounded-lg px-2 text-sm font-medium text-[var(--primary)] disabled:cursor-wait disabled:opacity-50" aria-label="Summarize this graph">
          <Sparkles size={14} /> {summarizing ? 'Summarizing…' : 'Summarize this graph'}
        </button>
        {summary && <p className="mb-3 rounded-xl bg-[var(--accent)]/50 p-3 text-sm" aria-live="polite">{summary}</p>}
        {(data.x_label || data.y_label) && (
          <div className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-[var(--muted-foreground)]">
            {data.x_label && <span>X: {data.x_label}</span>}
            {data.y_label && <span>Y: {data.y_label}</span>}
          </div>
        )}
        <div className="h-64 w-full min-w-0" role="img" aria-label={`Graph of ${data.y_label || 'values'} by ${data.x_label || 'category'}`}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData}>
              <defs>
                <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="var(--chart-1)" />
                  <stop offset="100%" stopColor="var(--chart-2)" />
                </linearGradient>
              </defs>
              <CartesianGrid vertical={false} strokeDasharray="3 3" stroke="var(--border)" />
              <XAxis dataKey="x" tick={{ fontSize: 11, fill: 'var(--muted-foreground)' }} />
              <YAxis width="auto" tickFormatter={value => Number(value).toLocaleString()} tick={{ fontSize: 11, fill: 'var(--muted-foreground)' }} />
              <Tooltip contentStyle={{ background: 'var(--card)', border: '1px solid var(--border)', borderRadius: 12, fontSize: 12 }} />
              <Bar dataKey="y" name={data.y_label || 'Value'} fill={`url(#${gradientId})`} maxBarSize={76} isAnimationActive={!reduceMotion} radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </motion.div>
  );
}
