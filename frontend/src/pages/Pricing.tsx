import { Link } from 'react-router';
import { ArrowRight, Check, Info } from 'lucide-react';
import Navbar from '@/components/Navbar';

export default function Pricing() {
  return <div className="min-h-screen bg-[var(--background)] text-[var(--foreground)]">
    <Navbar />
    <main className="mx-auto max-w-5xl px-6 pb-24 pt-36">
      <p className="mb-7 text-xs font-semibold uppercase tracking-[.18em] text-[var(--muted-foreground)]">Access / Qurate</p>
      <h1 className="max-w-3xl text-5xl font-semibold leading-[1.03] tracking-[-.06em] md:text-7xl">Start with your own data.</h1>
      <p className="mt-7 max-w-2xl text-lg leading-8 text-[var(--muted-foreground)]">Personal and team workspaces are available during beta. There is no paid plan or billing flow yet.</p>
      <div className="mt-14 grid gap-10 border-t border-[var(--border)] pt-9 md:grid-cols-[1fr_1fr]">
        <div><h2 className="text-2xl font-semibold tracking-[-.04em]">What you can use now</h2><ul className="mt-6 space-y-4 text-sm">{['Ask questions of your Qurate tables','Import Excel and CSV files','Review results as tables or charts','Confirm data-changing operations before execution','Create a separate team database and invite colleagues'].map(item => <li className="flex gap-3" key={item}><Check size={18} className="shrink-0 text-[var(--success)]" />{item}</li>)}</ul></div>
        <div className="border-l border-[var(--border)] pl-0 md:pl-10"><Info size={25} className="text-[var(--primary)]" /><h2 className="mt-5 text-2xl font-semibold tracking-[-.04em]">Team beta</h2><p className="mt-4 leading-7 text-[var(--muted-foreground)]">Owners and admins can invite colleagues as admins or members. Each team workspace has its own database. Published plans, billing, and SSO are still in development.</p><Link to="/signup" className="mt-7 inline-flex min-h-12 items-center gap-3 bg-[var(--primary)] px-5 font-semibold text-[var(--primary-foreground)] hover:opacity-90">Create an account <ArrowRight size={18} /></Link></div>
      </div>
    </main>
  </div>;
}
