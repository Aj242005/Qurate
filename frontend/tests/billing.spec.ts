import { test, expect, type Page } from '@playwright/test';

const free = { plan: 'free', status: 'none', used: 6, limit: 30, can_checkout: true, can_manage: false };
const pro = { plan: 'pro', status: 'active', used: 32, limit: 500, can_checkout: false, can_manage: true };
const prices: Record<string, [string, number]> = {
  US: ['USD', 1200], IN: ['INR', 49900], GB: ['GBP', 950], JP: ['JPY', 1850], KW: ['KWD', 3713],
};

async function setup(page: Page, options: {
  mode?: string;
  anonymous?: boolean;
  country?: string;
  account?: typeof free;
  rejectQuote?: boolean;
  badLink?: boolean;
  failCheckout?: boolean;
} = {}) {
  const calls: string[] = [];
  if (!options.anonymous) await page.addInitScript(() => {
    localStorage.setItem('qurate_auth_generation', '2026-12-02-full-reset');
    localStorage.setItem('accessToken', 'demo');
    localStorage.setItem('refreshToken', 'demo');
    localStorage.setItem('qurate_active_workspace', 'demo-workspace');
  });
  await page.route('https://*.dodopayments.com/**', route => route.fulfill({ body: 'Dodo test destination' }));
  await page.route('**/billing/**', async route => {
    const req = route.request();
    const url = new URL(req.url());
    const action = url.pathname.split('/').pop()!;
    calls.push(action);
    expect(req.headers()['x-workspace-id']).toBeUndefined();
    if (action === 'catalog' || action === 'quote') {
      expect(req.headers()['accesstoken']).toBeUndefined();
    } else {
      expect(req.headers()['accesstoken']).toBe('demo');
    }
    const respond = (json: unknown, status = 200) => route.fulfill({ json, status });
    switch (action) {
      case 'catalog': return respond({
        country: options.country || 'IN', mode: options.mode || 'test_mode',
        limits: { free: 30, pro: 500 }, countries: Object.keys(prices),
      });
      case 'quote': {
        if (options.rejectQuote) return respond({ detail: 'Unavailable' }, 503);
        const [currency, amount] = prices[url.searchParams.get('country')!];
        return respond({ currency, amount_minor: amount, total_minor: amount, source: 'dodo' });
      }
      case 'me':
      case 'sync': return respond(options.account || free);
      case 'checkout':
        expect(req.postDataJSON()).toEqual({ country: 'IN' });
        if (options.failCheckout) return respond({ detail: 'Check your subscription first.' }, 409);
        return respond({ url: options.badLink ? 'https://invalid.example' : 'https://checkout.dodopayments.com/demo' });
      case 'portal': return respond({ url: 'https://customer.dodopayments.com/demo' });
      default: throw new Error('Unexpected route ' + action);
    }
  });
  return calls;
}

for (const [country, display] of Object.entries({ IN: '499', GB: '9.50', JP: '1,850', KW: '3.713', US: '12' })) {
  test('correct minor units for ' + country, async ({ page }) => {
    await setup(page);
    await page.goto('/pricing');
    await page.getByLabel('Billing country').selectOption(country);
    await expect(page.locator('.q-plan-pro .q-price')).toContainText(display);
    await expect(page.locator('.q-plan-pro .q-price')).toContainText(prices[country][0]);
  });
}

for (const width of [320, 390, 768, 1440]) {
  test('fits a ' + width + 'px viewport', async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await setup(page);
    await page.goto('/billing');
    await expect(page.getByText('6 of 30 monthly AI requests used')).toBeVisible();
    await page.evaluate(() => document.fonts.ready);
    expect(await page.evaluate(() => document.body.scrollWidth)).toBeLessThanOrEqual(width);
  });
}

test('beta has no checkout and public pricing sends no tokens', async ({ page }) => {
  const calls = await setup(page, { mode: 'disabled', anonymous: true });
  await page.goto('/pricing');
  await expect(page.getByText('Available after beta')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Upgrade to Pro' })).toHaveCount(0);
  await page.getByRole('link', { name: 'Start for free' }).click();
  await expect(page).toHaveURL(/signup$/);
  expect(calls).not.toContain('me');
});

test('billing requires sign in', async ({ page }) => {
  await setup(page, { anonymous: true });
  await page.goto('/billing');
  await expect(page).toHaveURL(/login\?next=\/billing/);
});

test('checkout sends only the billing country', async ({ page }) => {
  await setup(page);
  await page.goto('/billing');
  await page.getByRole('button', { name: 'Upgrade to Pro' }).click();
  await expect(page).toHaveURL('https://checkout.dodopayments.com/demo');
});

test('query string never grants a plan', async ({ page }) => {
  await setup(page, { account: { ...free, status: 'pending', can_checkout: false } });
  await page.goto('/billing?checkout=return&status=succeeded&plan=pro');
  await expect(page.getByText(/Waiting for Dodo/)).toBeVisible();
  await expect(page.getByText(/6 of 30/)).toBeVisible();
  await expect(page.getByText(/Payment confirmed/)).toHaveCount(0);
});

test('paid account can manage in portal', async ({ page }) => {
  await setup(page, { account: pro });
  await page.goto('/billing?checkout=return');
  await expect(page.getByText(/Payment confirmed/)).toBeVisible();
  await page.getByRole('button', { name: 'Manage subscription' }).first().click();
  await expect(page).toHaveURL('https://customer.dodopayments.com/demo');
});

test('cancelled checkout keeps the free allowance', async ({ page }) => {
  await setup(page);
  await page.goto('/billing?checkout=cancelled');
  await expect(page.getByText(/You left checkout/)).toBeVisible();
  await expect(page.getByText(/6 of 30/)).toBeVisible();
});

test('quote failure prevents purchase', async ({ page }) => {
  await setup(page, { rejectQuote: true });
  await page.goto('/billing');
  await expect(page.getByRole('alert')).toContainText('Price unavailable');
  await expect(page.getByRole('button', { name: 'Upgrade to Pro' })).toBeDisabled();
});

for (const failure of ['badLink', 'failCheckout']) {
  test('stays on billing after ' + failure, async ({ page }) => {
    await setup(page, { [failure]: true });
    await page.goto('/billing');
    await page.getByRole('button', { name: 'Upgrade to Pro' }).click();
    await expect(page.getByRole('alert')).toBeVisible();
    await expect(page).toHaveURL(/billing$/);
  });
}

test('signing in after checkout resumes verification without copying payment parameters', async ({ page }) => {
  const calls = await setup(page, { anonymous: true, account: pro });
  await page.route('**/login', route => {
    if (route.request().method() !== 'POST') return route.continue();
    return route.fulfill({ json: { status: 200, anotherValid: {
      user: { name: 'Test', email: 'test@example.org', user_id: 'demo' }, accessToken: 'demo', refreshToken: 'demo',
    } } });
  });
  await page.goto('/billing?checkout=return&payment_id=private&status=succeeded');
  await expect(page.locator('#login-email')).toBeVisible();
  expect(new URL(page.url()).searchParams.get('next')).toBe('/billing?checkout=return');
  await page.locator('#login-email').fill('test@example.org');
  await page.locator('#login-password').fill('only-for-local-testing');
  await page.locator('button[type="submit"]').click();
  await expect(page.getByText(/Payment confirmed/)).toBeVisible();
  expect(calls).toContain('sync');
  expect(new URL(page.url()).search).toBe('?checkout=return');
});

test('failed session refresh returns to login with the billing destination', async ({ page }) => {
  await setup(page);
  await page.route('**/billing/sync', route => route.fulfill({ status: 410, json: {} }));
  await page.route('**/refresh', route => route.fulfill({ status: 401, json: {} }));
  await page.goto('/billing?checkout=return');
  await expect(page.locator('#login-email')).toBeVisible();
  expect(new URL(page.url()).searchParams.get('next')).toBe('/billing?checkout=return');
});

test('payment delay stops polling, manual refresh can still confirm', async ({ page }) => {
  const calls = await setup(page, { account: { ...free, status: 'pending', can_checkout: false } });
  await page.clock.install();
  await page.goto('/billing?checkout=return');
  await expect(page.getByText(/Waiting for Dodo/)).toBeVisible();
  for (let i = 0; i < 5; i++) {
    const before = calls.filter(c => c === 'sync').length;
    await page.clock.fastForward(4000 * 2 ** i + 100);
    await expect.poll(() => calls.filter(c => c === 'sync').length).toBeGreaterThan(before);
    await page.waitForLoadState('networkidle');
  }
  await expect(page.getByText(/longer than expected/)).toBeVisible();
  await page.route('**/billing/sync', route => route.fulfill({ json: pro }));
  await page.getByRole('button', { name: 'Refresh plan' }).click();
  await expect(page.getByText(/Payment confirmed/)).toBeVisible();
});

test('saved country persists over a later location hint', async ({ page }) => {
  await setup(page, { country: 'GB' });
  await page.goto('/pricing');
  await page.getByLabel('Billing country').selectOption('JP');
  await page.reload();
  await expect(page.getByLabel('Billing country')).toHaveValue('JP');
  await expect(page.locator('.q-plan-pro .q-price')).toContainText('JPY');
});
