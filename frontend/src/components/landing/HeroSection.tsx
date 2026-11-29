import { useState } from 'react';
import { motion, useReducedMotion } from 'motion/react';
import { useNavigate } from 'react-router';
import { ArrowRight, BarChart3, Database, FileSpreadsheet, Mic, ShieldCheck, Table2, WandSparkles } from 'lucide-react';
import GradientButton from '@/components/ui/GradientButton';

const proofPoints = [
  { icon: Mic, label: 'Voice prompts in 12+ languages' },
  { icon: FileSpreadsheet, label: 'Excel and CSV become databases' },
  { icon: ShieldCheck, label: 'SQL generated with safety checks' },
];

const sampleRows = [
  ['North', '$62,400', '+18%'],
  ['West', '$48,900', '+11%'],
  ['South', '$41,700', '+9%'],
];
const chartBars = [
  { label: 'North', height: 80 },
  { label: 'West', height: 62 },
  { label: 'South', height: 52 },
];

export default function HeroSection() {
  const navigate = useNavigate();
  const [showGraph, setShowGraph] = useState(false);
  const reduceMotion = Boolean(useReducedMotion());

  return (
    <section className="hero-shell relative overflow-hidden px-6 pb-20 pt-28 md:pb-24 md:pt-32">
      <div className="mx-auto grid max-w-7xl items-center gap-12 lg:grid-cols-[0.95fr_1.05fr]">
        <motion.div
          initial={{ opacity: 1, y: 0 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.55, ease: 'easeOut' }}
          className="max-w-3xl"
        >
          <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-[var(--border)] bg-[var(--card)] px-3 py-2 text-sm font-medium text-[var(--muted-foreground)]">
            <span className="flex h-2 w-2 rounded-full bg-[var(--success)]" />
            Built for people who do not speak SQL
          </div>

          <h1 className="max-w-4xl text-5xl font-black leading-[1.02] tracking-[-0.035em] text-[var(--foreground)] md:text-7xl">
            Your data already has the answers. Just ask.
          </h1>

          <p className="mt-6 max-w-2xl text-lg leading-8 text-[var(--muted-foreground)] md:text-xl">
            A calm, conversational space for turning voice, spreadsheets, and everyday questions into answers you can trust.
          </p>

          <div className="mt-8 flex flex-col gap-3 sm:flex-row">
            <GradientButton size="lg" onClick={() => navigate('/signup')}>
              Start querying free
              <ArrowRight size={18} className="ml-2" />
            </GradientButton>
            <GradientButton size="lg" variant="outline" onClick={() => navigate('/dashboard')}>
              View product demo
            </GradientButton>
          </div>

          <div className="mt-8 grid gap-3 sm:grid-cols-3">
            {proofPoints.map((point) => (
              <div key={point.label} className="flex items-center gap-3 rounded-xl border border-[var(--border)] bg-[var(--card)] p-3 text-sm text-[var(--muted-foreground)]">
                <point.icon size={18} className="shrink-0 text-[var(--primary)]" />
                <span>{point.label}</span>
              </div>
            ))}
          </div>
        </motion.div>

        <motion.div
          initial={{ opacity: 1, y: 0, scale: 1 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={{ duration: 0.7, delay: 0.08, ease: 'easeOut' }}
          className="product-shadow relative rounded-2xl border border-[var(--border)] bg-[var(--card)] p-3"
        >
          <div aria-hidden className="signal-orbit" />
          <div aria-hidden className="query-scan" />
          <div className="rounded-2xl border border-[var(--border)] bg-[var(--background)]">
            <div className="flex items-center justify-between border-b border-[var(--border)] px-4 py-3">
              <div className="flex items-center gap-2">
                <Database size={18} className="text-[var(--primary)]" />
                <span className="text-sm font-semibold">sales_upload.db</span>
              </div>
              <span className="rounded-full bg-[var(--success)]/12 px-3 py-1 text-xs font-semibold text-[var(--success)]">
                Ready
              </span>
            </div>

            <div className="grid gap-0 md:grid-cols-[0.95fr_1.05fr]">
              <div className="border-b border-[var(--border)] p-5 md:border-b-0 md:border-r">
                <div className="mb-4 flex items-center gap-2 text-sm font-semibold">
                  <Mic size={16} className="text-[var(--primary)]" />
                  Natural prompt
                </div>
                <div className="rounded-xl border border-[var(--border)] bg-[var(--card)] p-4 text-sm leading-6 text-[var(--foreground)]">
                  <div className="mb-3 flex items-center gap-2 text-xs font-semibold text-[var(--primary)]">
                    <WandSparkles size={14} />
                    Understanding your question
                  </div>
                  "From the sales sheet, compare Q1 revenue by region and highlight the strongest market."
                </div>
                <div className="mt-4 rounded-xl border border-[var(--border)] bg-[var(--card)] p-4">
                  <div className="mb-3 flex items-center justify-between text-xs text-[var(--muted-foreground)]">
                    <span>Generated SQL</span>
                    <span>audited</span>
                  </div>
                  <code className="block whitespace-pre-wrap text-xs leading-5 text-[var(--muted-foreground)]">
                    SELECT region, revenue, growth FROM sales_q1 ORDER BY revenue DESC;
                  </code>
                </div>
              </div>

              <div className="p-5">
                <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-sm font-semibold">
                    {showGraph ? <BarChart3 size={16} className="text-[var(--primary)]" /> : <Table2 size={16} className="text-[var(--primary)]" />}
                    Instant result
                  </div>
                  <div role="group" aria-label="Choose result preview" className="flex rounded-lg border border-[var(--border)] p-0.5">
                    <button type="button" onClick={() => setShowGraph(false)} aria-pressed={!showGraph} className="focus-ring min-h-10 rounded-md px-3 text-xs font-medium aria-pressed:bg-[var(--accent)] aria-pressed:text-[var(--foreground)]">
                      Table
                    </button>
                    <button type="button" onClick={() => setShowGraph(true)} aria-pressed={showGraph} className="focus-ring min-h-10 rounded-md px-3 text-xs font-medium aria-pressed:bg-[var(--accent)] aria-pressed:text-[var(--foreground)]">
                      Graph
                    </button>
                  </div>
                </div>
                <div className="relative h-[218px] [perspective:900px]">
                  <motion.div
                    animate={{ rotateY: showGraph && !reduceMotion ? 180 : 0 }}
                    transition={{ duration: reduceMotion ? 0.14 : 0.55, ease: [0.16, 1, 0.3, 1] }}
                    className="relative h-full [transform-style:preserve-3d]"
                  >
                    <div aria-hidden={showGraph} className="absolute inset-0 overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--card)] [backface-visibility:hidden]">
                      <table className="w-full text-left text-sm">
                        <thead className="bg-[var(--accent)]/70 text-xs text-[var(--muted-foreground)]">
                          <tr>
                            <th scope="col" className="px-3 py-3 font-semibold">Region</th>
                            <th scope="col" className="px-3 py-3 font-semibold">Revenue</th>
                            <th scope="col" className="px-3 py-3 font-semibold">Growth</th>
                          </tr>
                        </thead>
                        <tbody>
                          {sampleRows.map((row) => (
                            <tr key={row[0]} className="border-t border-[var(--border)]">
                              {row.map((cell, index) => (
                                <td key={cell} className={`px-3 py-3 ${index === 2 ? 'font-semibold text-[var(--success)]' : ''}`}>
                                  {cell}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <div aria-hidden={!showGraph || reduceMotion} role="img" aria-label={`Sample revenue by region: ${sampleRows.map(([region, revenue]) => `${region}, ${revenue}`).join('; ')}`} className="absolute inset-0 flex items-end gap-3 rounded-xl border border-[var(--border)] bg-[var(--card)] p-5 [backface-visibility:hidden] [transform:rotateY(180deg)]">
                      {chartBars.map(({ label, height }, index) => (
                        <div key={label} className="flex h-full flex-1 flex-col items-center justify-end gap-2">
                          <motion.div
                            initial={reduceMotion ? false : { height: 0 }}
                            whileInView={reduceMotion ? undefined : { height: `${height}%` }}
                            viewport={{ once: true }}
                            transition={{ duration: 0.55, delay: index * 0.05, ease: 'easeOut' }}
                            className="w-full rounded-t-lg bg-[var(--primary)]"
                            style={{ opacity: 1 - index * 0.08 }}
                          />
                          <span className="text-xs text-[var(--muted-foreground)]">{label}</span>
                        </div>
                      ))}
                    </div>
                    {reduceMotion && showGraph && (
                      <div role="img" aria-label={`Sample revenue by region: ${sampleRows.map(([region, revenue]) => `${region}, ${revenue}`).join('; ')}`} className="absolute inset-0 flex items-end gap-3 rounded-xl border border-[var(--border)] bg-[var(--card)] p-5">
                        {chartBars.map(({ label, height }, index) => (
                          <div key={label} className="flex h-full flex-1 flex-col items-center justify-end gap-2">
                            <div className="w-full rounded-t-lg bg-[var(--primary)]" style={{ height: `${height}%`, opacity: 1 - index * 0.08 }} />
                            <span className="text-xs text-[var(--muted-foreground)]">{label}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </motion.div>
                </div>
              </div>
            </div>
          </div>
        </motion.div>
      </div>
    </section>
  );
}
