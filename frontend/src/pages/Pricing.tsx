import { useEffect, useState } from 'react';
import { useSelector } from 'react-redux';
import { Link, useSearchParams } from 'react-router';
import { ArrowRight, Check, ExternalLink, RefreshCw } from 'lucide-react';
import Navbar from '@/components/Navbar';
import type { RootState } from '@/store/store';
import { billingRequest, countryHint, money, type Catalog, type Membership, type Quote } from '@/lib/billing';
import './pricing.css';

const names = new Intl.DisplayNames(undefined, { type: 'region' });
const regionName = (country: string) => names.of(country) || country;
const planName = { beta: 'Free beta', free: 'Free', pro: 'Pro' };

function Usage({ account }: { account: Membership }) {
  const until = account.until && new Date(account.until * 1000).toLocaleDateString(undefined, { dateStyle: 'medium' });
  return <div>
    <h2>{planName[account.plan]}</h2>
    {account.limit && <>
      <p>{account.used} of {account.limit} monthly AI requests used</p>
      <progress className="mt-2 block h-2 w-full max-w-md" max={account.limit} value={account.used} aria-label="Monthly usage" />
    </>}
    {account.plan === 'pro' && until && <p>{account.cancel_scheduled ? 'Access ends' : 'Next billing date'} {until}</p>}
    {account.plan === 'free' && !account.can_checkout && <p>
      {account.status === 'pending' ? 'Waiting for payment confirmation.' : 'Pro is inactive. Check your subscription or payment method.'}
    </p>}
  </div>;
}

export default function Pricing() {
  const signedIn = useSelector((s: RootState) => s.auth.isAuthenticated);
  const [params] = useSearchParams();
  const returned = params.get('checkout') === 'return';
  const [catalog, setCatalog] = useState<Catalog>();
  const [account, setAccount] = useState<Membership>();
  const [country, setCountry] = useState('');
  const [price, setPrice] = useState<{ country: string; quote?: Quote; error?: string }>();
  const [busy, setBusy] = useState('');
  const [pollingStopped, setPollingStopped] = useState(false);
  const [error, setError] = useState('');
  const [refresh, setRefresh] = useState(0);
  const beta = catalog?.mode === 'disabled';
  const quote = price?.country === country ? price.quote : undefined;

  useEffect(() => {
    let stopped = false;
    let timer: number | undefined;
    const load = async () => {
      const data = await billingRequest<Catalog>('catalog');
      if (stopped) return;
      setCatalog(data);
      setCountry(countryHint(data));
      if (!signedIn) return;
      const shouldSync = data.mode !== 'disabled' && (returned || refresh > 0);
      const sync = async (attempt: number) => {
        const current = await billingRequest<Membership>(shouldSync ? 'sync' : 'me', shouldSync);
        if (stopped) return;
        setAccount(current);
        if (returned && ['checkout', 'pending'].includes(current.status)) {
          if (attempt >= 5) {
            setPollingStopped(true);
            return;
          }
          timer = window.setTimeout(() => {
            sync(attempt + 1).catch(() => {
              if (!stopped) setPollingStopped(true);
            });
          }, 4000 * 2 ** attempt);
        }
      };
      await sync(0);
    };
    load().catch(() => {
      if (!stopped) setError('Could not load your plan. Please retry.');
    });
    return () => { stopped = true; window.clearTimeout(timer); };
  }, [signedIn, returned, refresh]);

  useEffect(() => {
    if (!country) return;
    let stopped = false;
    const update = async () => {
      if (document.hidden) return;
      try {
        const value = await billingRequest<Quote>('quote?country=' + country);
        if (!stopped) setPrice({ country, quote: value });
      } catch {
        if (!stopped) setPrice({ country, error: 'Price unavailable. Retry or select a different billing country.' });
      }
    };
    void update();
    const timer = window.setInterval(update, 60000);
    document.addEventListener('visibilitychange', update);
    return () => {
      stopped = true;
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', update);
    };
  }, [country, refresh]);

  const retry = () => {
    setError('');
    setPollingStopped(false);
    setRefresh(n => n + 1);
  };

  const openBilling = async (path: 'checkout' | 'portal') => {
    setBusy(path);
    setError('');
    try {
      const { url } = await billingRequest<{ url: string }>(path, true, path === 'checkout' ? { country } : undefined);
      const target = new URL(url);
      if (target.protocol !== 'https:' || !target.hostname.endsWith('.dodopayments.com')) throw new Error('Invalid checkout destination.');
      window.location.assign(target.href);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not open billing. Please retry.');
      setBusy('');
    }
  };

  return <div className="q-billing">
    <Navbar />
    <main>
      <div className="q-billing-intro">
        <div>
          <span className="q-kicker">{signedIn ? 'Account / Billing' : 'Monthly plans'}</span>
          <h1>One plan <em>per person.</em></h1>
          <p>Invite your team on either plan. Each person uses their own allowance across all workspaces.</p>
        </div>
        {catalog && <label>Billing country
          <select value={country} disabled={!!busy} onChange={e => {
            setCountry(e.target.value);
            localStorage.setItem('qurate_country', e.target.value);
          }}>
            {[...catalog.countries].sort((a, b) => regionName(a).localeCompare(regionName(b))).map(c =>
              <option key={c} value={c}>{regionName(c)}</option>)}
          </select>
        </label>}
      </div>
      {!catalog && !error && <p role="status">Loading plans…</p>}
      {catalog && <>
        {beta && <p className="q-billing-note">Qurate is free during beta. The plans below show proposed launch pricing. No card is required.</p>}
        {catalog.mode === 'test_mode' && <p className="q-billing-note">Test mode. Use Dodo test payment details only. No real charges will be made.</p>}
        {returned && account && ['checkout', 'pending'].includes(account.status) && !beta &&
          <p role="status" className="q-billing-note">{pollingStopped
            ? 'Confirmation is taking longer than expected. Refresh your plan to check again before retrying payment.'
            : 'Waiting for Dodo to confirm your payment. This page will check again automatically.'}</p>}
        {returned && account?.plan === 'pro' && <p role="status" className="q-billing-note">Payment confirmed. Pro is active across your workspaces.</p>}
        {params.get('checkout') === 'cancelled' && <p role="status" className="q-billing-note">You left checkout. You can return when you’re ready.</p>}
        {account && !beta && <section className="q-usage" aria-label="Current subscription">
          <Usage account={account} />
          <div className="flex flex-wrap gap-3">
            <button type="button" disabled={!!busy} onClick={retry}><RefreshCw size={14} /> Refresh plan</button>
            {account.can_manage && <button type="button" disabled={!!busy} onClick={() => openBilling('portal')}>
              {busy === 'portal' ? 'Opening portal…' : 'Manage subscription'} <ExternalLink size={15} />
            </button>}
          </div>
        </section>}
      </>}
      {(error || (price?.country === country && price.error)) && <div role="alert" className="q-billing-note">
        {error || price?.error} <button type="button" className="underline" onClick={retry}>Retry</button>
      </div>}
      {catalog && <>
        <div className="q-plans">
          <article>
            <div className="q-plan-title"><h2>Free</h2><span>01</span></div>
            <div className="q-price"><strong>{quote ? money(quote.currency, 0) : '0'}</strong> / month</div>
            <ul>
              <li><Check />{catalog.limits.free} AI requests a month</li>
              <li><Check />Personal and team workspaces</li>
              <li><Check />Excel and CSV imports</li>
              <li><Check />Tables, charts and saved dashboards</li>
            </ul>
            <Link className="q-billing-action" to={signedIn ? '/dashboard' : '/signup'}>
              {signedIn ? 'Open workspace' : 'Start for free'} <ArrowRight size={17} />
            </Link>
          </article>
          <article className="q-plan-pro">
            <div className="q-plan-title"><h2>Pro</h2><span>02</span></div>
            <div className="q-price" aria-live="polite"><strong>
              {quote ? money(quote.currency, quote.amount_minor) : price?.country === country && price.error ? '—' : '…'}
            </strong>{quote && <span>{quote.currency} / month</span>}</div>
            <ul>
              <li><Check />{catalog.limits.pro} AI requests a month</li>
              <li><Check />Everything included in Free</li>
              <li><Check />One subscription across all your teams</li>
              <li><Check />Monthly renewal, cancel in the billing portal</li>
            </ul>
            {beta ? <p className="q-billing-action">Available after beta</p>
              : !signedIn ? <Link className="q-billing-action" to="/signup?next=/billing">Get started with Pro <ArrowRight size={17} /></Link>
              : account?.can_manage && !account.can_checkout ?
                <button className="q-billing-action" disabled={!!busy} onClick={() => openBilling('portal')}>Manage subscription <ExternalLink size={16} /></button>
              : <button className="q-billing-action" disabled={!!busy || !account?.can_checkout || quote?.source !== 'dodo'}
                  onClick={() => openBilling('checkout')}>
                  {busy === 'checkout' ? 'Opening Dodo…' : returned && account?.status === 'checkout' ? 'Resume checkout' : 'Upgrade to Pro'} <ArrowRight size={17} />
                </button>}
          </article>
        </div>
        <div className="q-price-notes">
          <p>{quote?.source === 'estimate' && <>Indicative conversion of US$12 using <a href="https://frankfurter.dev/">Frankfurter</a> rates dated {quote.rate_date}. </>}
            {quote?.source === 'dodo' && quote.total_minor != null && <>Estimated monthly total including tax is {money(quote.currency, quote.total_minor)}. </>}
            Dodo Payments confirms currency, taxes and the final price using your billing address at checkout.</p>
          <p>One successful prompt, summary or routine draft uses one request. The allowance resets on the first day of each month at 00:00 UTC. Unused requests expire.</p>
        </div>
      </>}
    </main>
  </div>;
}
