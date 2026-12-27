import { apiFetch } from './api';

export type Catalog = {
  countries: string[];
  country: string | null;
  mode: 'disabled' | 'test_mode' | 'live_mode';
  limits: { free: number; pro: number };
};
export type Quote = {
  currency: string;
  amount_minor: number;
  total_minor?: number;
  source: 'list' | 'estimate' | 'dodo';
  rate_date?: string;
};
export type Membership = {
  plan: 'beta' | 'free' | 'pro';
  status: string;
  used: number;
  limit: number | null;
  until: number | null;
  cancel_scheduled: boolean;
  can_manage: boolean;
  can_checkout: boolean;
};

export async function billingRequest<T>(path: string, post = false, body?: object): Promise<T> {
  const result = await apiFetch<T & { detail?: string }>('/billing/' + path, {
    method: post ? 'POST' : 'GET', body,
  });
  if (!result.ok) {
    throw new Error(typeof result.data.detail === 'string' ? result.data.detail : 'Could not load billing. Try again shortly.');
  }
  return result.data;
}

export function countryHint(catalog: Catalog) {
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const region = new Intl.Locale(navigator.language).region;
  const india = zone === 'Asia/Kolkata' || zone === 'Asia/Calcutta';
  const saved = localStorage.getItem('qurate_country');
  return [saved, catalog.country, india ? 'IN' : region].find(code => code && catalog.countries.includes(code)) || 'US';
}

export function money(currency: string, minor: number) {
  const options = { style: 'currency', currency } as const;
  const digits = new Intl.NumberFormat(undefined, options).resolvedOptions().maximumFractionDigits ?? 2;
  const major = minor / 10 ** digits;
  return new Intl.NumberFormat(undefined, { ...options, minimumFractionDigits: Number.isInteger(major) ? 0 : digits }).format(major);
}
