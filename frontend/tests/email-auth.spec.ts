import { test, expect, type Page } from '@playwright/test';

const email = 'member@example.org';
const auth = '/auth/email/';
const code = '012345';
const challenge = 'b'.repeat(48);

async function setup(page: Page, delivery = 'configured') {
  const requests: string[] = [];
  await page.route('**/auth/email/**', async route => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    requests.push(path);
    expect(req.headers()['accesstoken']).toBeUndefined();
    expect(req.headers()['x-workspace-id']).toBeUndefined();
    if (path === auth + 'status') return route.fulfill({ json: { delivery } });
    const body = req.postDataJSON();
    expect(body.email).toBe(email);
    if (path === auth + 'request') {
      expect(Object.keys(body).sort()).toEqual(['email', 'purpose']);
      requests.push(body.purpose);
      return route.fulfill({ status: 202, json: { challenge_id: challenge, expires_in: 600, resend_after: 60 } });
    }
    expect(body.challenge_id).toBe(challenge);
    if (body.code !== code) return route.fulfill({ status: 400, json: { detail: 'That code is incorrect or expired.' } });
    if (path === auth + 'reset') {
      expect(body.new_password).toBe('a new password!');
      return route.fulfill({ json: { status: 200 } });
    }
    expect(path).toBe(auth + 'verify');
    return route.fulfill({ json: { status: 200, anotherValid: {
      accessToken: 'test-access', refreshToken: 'test-refresh', user: { email, name: 'Test', user_id: 'test' },
    } } });
  });
  await page.route('**/billing/**', route => route.fulfill({ json: { mode: 'disabled', countries: ['US'],
    limits: { free: 30, pro: 500 }, amount_minor: 1200, currency: 'USD', plan: 'beta' } }));
  await page.goto('/login?next=/billing');
  await page.locator('#login-email').fill(email);
  return requests;
}

async function begin(page: Page, reset = false) {
  await page.getByRole('button', { name: reset ? 'Forgot password?' : 'Email code' }).click();
  await page.getByRole('button', { name: reset ? 'Send reset code' : 'Send sign-in code' }).click();
  await expect(page.locator('#login-code')).toBeVisible();
}

test('one-time code signs in and preserves billing return', async ({ page }) => {
  const calls = await setup(page);
  await begin(page);
  await page.locator('#login-code').fill('012 345');
  await expect(page.locator('#login-code')).toHaveValue(code);
  await page.getByRole('button', { name: 'Verify and sign in' }).click();
  await expect(page).toHaveURL(/\/billing$/);
  expect(calls).toContain('login');
  expect(await page.evaluate(() => localStorage.getItem('accessToken'))).toBe('test-access');
  expect(await page.evaluate(() => JSON.stringify(localStorage))).not.toContain(code);
});

test('password reset requires confirmation, then returns to password login', async ({ page }) => {
  const calls = await setup(page);
  await begin(page, true);
  await page.locator('#login-code').fill(code);
  await page.locator('#reset-password').fill('a new password!');
  await page.locator('#repeat-password').fill('a different password!');
  await page.getByRole('button', { name: 'Change password' }).click();
  await expect(page.getByRole('alert')).toContainText('do not match');
  expect(calls).not.toContain(auth + 'reset');
  await page.locator('#repeat-password').fill('a new password!');
  await page.getByRole('button', { name: 'Change password' }).click();
  await expect(page.getByRole('status')).toContainText('Password changed');
  await expect(page.locator('#login-password')).toHaveValue('');
  await expect(page.locator('#login-email')).toHaveValue(email);
  expect(calls).toContain('reset');
  expect(calls).not.toContain(auth + 'verify');
  expect(await page.evaluate(() => localStorage.getItem('accessToken'))).toBe(null);
});

test('wrong code stays on the form with a retry message', async ({ page }) => {
  await setup(page);
  await begin(page);
  await page.locator('#login-code').fill('999999');
  await page.getByRole('button', { name: 'Verify and sign in' }).click();
  await expect(page.getByRole('alert')).toContainText('incorrect or expired');
  await expect(page.locator('#login-code')).toBeVisible();
});

test('resend counts down and clears the old code', async ({ page }) => {
  await page.clock.install();
  const calls = await setup(page);
  await begin(page);
  await page.locator('#login-code').fill('123456');
  const resend = page.getByRole('button', { name: /Resend code/ });
  await expect(resend).toBeDisabled();
  await page.clock.fastForward(61000);
  await resend.click();
  await expect(page.locator('#login-code')).toHaveValue('');
  expect(calls.filter(s => s === auth + 'request')).toHaveLength(2);
});

test('email delivery unavailable keeps password login accessible', async ({ page }) => {
  await setup(page, 'unavailable');
  await page.getByRole('button', { name: 'Email code' }).click();
  await expect(page.getByRole('alert')).toContainText('temporarily unavailable');
  await expect(page.getByRole('button', { name: 'Send sign-in code' })).toBeDisabled();
  await page.getByRole('button', { name: 'Password', exact: true }).click();
  await expect(page.locator('#login-password')).toBeEnabled();
});

for (const width of [320, 390, 1280]) {
  test('recovery at ' + width + 'px shows sender limitation and fits viewport', async ({ page }) => {
    await page.setViewportSize({ width, height: 720 });
    await setup(page, 'testing');
    await begin(page, true);
    await expect(page.getByText(/Only the inbox/)).toBeVisible();
    expect(await page.evaluate(() => document.body.scrollWidth)).toBeLessThanOrEqual(width);
    await page.getByRole('button', { name: 'Change email' }).click();
    await expect(page.locator('#login-email')).toHaveValue(email);
    await expect(page.locator('#login-code')).toHaveCount(0);
  });
}
