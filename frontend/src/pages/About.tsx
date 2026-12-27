import { Link } from 'react-router';
import { ArrowRight, ChartNoAxesCombined, Database, ShieldCheck, Speech } from 'lucide-react';
import Navbar from '@/components/Navbar';

const capabilities = [
  { icon: Database, title: 'Start with your data', description: 'Import a spreadsheet or create tables within your Qurate database.' },
  { icon: Speech, title: 'Ask in plain language', description: 'Type a question or use browser voice input in a supported language.' },
  { icon: ChartNoAxesCombined, title: 'Read the result', description: 'Inspect the answer in a table or chart and request a summary when you need one.' },
  { icon: ShieldCheck, title: 'Review changes', description: 'A data-changing operation is shown for confirmation before execution.' },
];

export default function About() {
  return <div className="min-h-screen bg-[var(--background)] text-[var(--foreground)]">
    <Navbar />
    <main>
      <section className="bg-[#07162b] px-6 pb-28 pt-40 text-[#f7f9f9] md:pb-36">
        <div className="mx-auto grid max-w-7xl gap-12 md:grid-cols-[1.1fr_.9fr]">
          <div><span className="text-xs font-semibold font-mono tracking-[.06em] text-[#83c9ef]">ABOUT / QURATE</span><h1 className="mt-7 text-5xl font-semibold leading-[1.02] tracking-[-.04em] md:text-7xl">SQL for the <em className="font-normal [font-family:var(--type-italic)]">whole team.</em></h1></div>
          <div className="flex flex-col justify-end"><p className="max-w-lg text-lg leading-8 text-[#b8d4e6]">Qurate turns questions into SQL. Analysts can give teammates access to specific tables and columns, so everyone can explore the data they need.</p><Link to="/signup" className="mt-8 inline-flex w-fit min-h-12 items-center gap-3 bg-[#83c9ef] px-5 font-semibold text-[#07162b] hover:bg-[#a7dcf7]">Start with your data <ArrowRight size={18} /></Link></div>
        </div>
      </section>
      <section className="mx-auto max-w-7xl px-6 py-20 md:py-28"><div className="mb-14 flex items-end justify-between gap-8 border-b border-[var(--border)] pb-7"><h2 className="max-w-2xl text-4xl font-semibold tracking-[-.055em] md:text-6xl">How Qurate works today.</h2><span className="hidden text-xs font-semibold tracking-[.18em] text-[var(--muted-foreground)] md:block">PERSONAL + TEAM WORKSPACES / BETA</span></div><div className="grid gap-10 md:grid-cols-2">{capabilities.map((item, index) => <article key={item.title} className="border-t border-[var(--border)] pt-6"><div className="flex items-center justify-between"><item.icon size={27} strokeWidth={1.5} className="text-[var(--success)]" /><span className="text-xs text-[var(--muted-foreground)]">0{index + 1}</span></div><h3 className="mt-7 text-2xl font-semibold tracking-[-.04em]">{item.title}</h3><p className="mt-3 max-w-md leading-7 text-[var(--muted-foreground)]">{item.description}</p></article>)}</div></section>
      <section className="border-t border-[var(--border)] px-6 py-16"><div className="mx-auto flex max-w-7xl flex-col justify-between gap-5 md:flex-row"><div><strong className="text-lg">Qurate</strong><p className="mt-2 text-sm text-[var(--muted-foreground)]">Ask questions about your data in plain English.</p></div><div className="flex gap-6 text-sm"><Link to="/">Home</Link><Link to="/pricing">Pricing</Link><Link to="/login">Sign in</Link></div></div></section>
    </main>
  </div>;
}
