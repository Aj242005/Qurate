// Only keep known UI state. A provider return URL can also contain payment
// identifiers and arbitrary status flags that must never decide entitlement.
const billingPaths = ['/billing', '/billing?checkout=return', '/billing?checkout=cancelled'];

export function afterLogin(next: string | null) {
  if (next && (billingPaths.includes(next) || next.startsWith('/join?token='))) return next;
  return '/dashboard';
}

export function loginDestination({ pathname, search }: { pathname: string; search: string }) {
  if (pathname !== '/billing') return '/login';
  const checkout = new URLSearchParams(search).get('checkout');
  const next = billingPaths.find(path => path === '/billing?checkout=' + checkout);
  return next ? '/login?next=' + encodeURIComponent(next) : '/login?next=/billing';
}
