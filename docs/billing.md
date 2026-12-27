# Qurate plans and Dodo Payments

Qurate starts in a free, unmetered beta. The public pricing page shows proposed prices. Checkout remains off until a server operator explicitly selects a Dodo environment. Team workspaces are included on both plans. A subscription belongs to one Qurate user across their personal database and every team they join. Invitations never add a paid seat or change database permissions.

## Launch recommendation

| Monthly plan | India | Other markets | AI requests per person |
| --- | ---: | ---: | ---: |
| Free | ₹0 | $0 | 30 |
| Pro | ₹499 | US$12 base, localized at checkout | 500 |

These are pre-tax pricing hypotheses. Start monthly, measure actual costs and retention, then decide whether an annual commitment makes sense.

[AI2SQL](https://ai2sql.io/pricing) lists $9 Starter, $19 Pro and $39 Team. A $12 plan gives a small team a way to pay only for frequent users while retaining collaboration for occasional users. In India, [Power BI Pro](https://www.microsoft.com/en-in/microsoft-fabric/features/power-bi/pricing) lists ₹1,165 per person per month with annual billing and GST extra. It covers a broader set of analytics workflows. ₹499 is a deliberate India launch price for a narrower tool. Neither comparison establishes willingness to pay.

[Dodo's published fees](https://dodopayments.com/pricing) imply about $11.06 on a $12 US domestic card subscription after 4% plus $0.40 and a 0.5% subscription fee, before any other costs. India domestic pricing is 4% plus US$0.15, with the subscription surcharge. Budget separately for payment method, conversion, taxes, refunds and support. At a target 70% contribution margin on US net receipts, all variable costs combined have roughly $3.32 per user per month, or $0.0066 per request at full usage. Compute the equivalent from actual INR payouts before expanding the allowance.

For the first two paid cohorts, compare conversion after the first successful query, monthly active teammates, free users hitting the cap, renewal rate, refunds, and actual model and database costs by market. Include retries and free usage in the cost calculation. Aggregate counts and costs without retaining prompts, SQL, results or payment payloads in analytics.

## Country and currency

- The pricing page uses the saved selection first, then a trusted edge country hint. Otherwise it uses the browser locale with an India time-zone hint and a US fallback. The visitor can correct this selection. It is a display preference.
- In beta, India and the US use fixed list prices. Other markets use dated [Frankfurter reference rates](https://frankfurter.dev/) where available. The API fetches the same USD feed for all visitors, caches it hourly and falls back to USD if rates are unavailable or over seven days old. These are daily estimates.
- When enabled, the page requests a [Dodo checkout preview](https://docs.dodopayments.com/api-reference/checkout-sessions/preview) every minute while visible and when reopened. Qurate revalidates the product and fetches an uncached preview before opening checkout. A provider error blocks purchase. Dodo confirms the final amount and tax using the billing address.
- Configure [localized pricing](https://docs.dodopayments.com/features/localized-pricing) with an India override and [Adaptive Currency](https://docs.dodopayments.com/features/adaptive-currency) for supported international markets. Consider absorbing conversion fees so the displayed amount stays predictable. A matching country rule already absorbs that fee. Confirm the settlement amounts in test mode and reconcile the first real payouts.

## Prepare test mode

1. Use an isolated staging backend and databases. Create a recurring, single-quantity Pro product in Dodo test mode. Set the billing frequency to one month and choose a subscription duration that allows repeated renewals. Choose USD 12.00 (1200 minor units), taxes exclusive, no automatic discount, no purchasing power parity, and no trial. Choose `by_country` and set India to INR 499.00 (49900 minor units). Enable Adaptive Currency.
2. Configure the Dodo webhook at `https://<public-api-host>/billing/webhook`. Forward the original body and the three Standard Webhooks headers unchanged. Subscribe to subscription and payment lifecycle events, successful refunds and disputes. Use the signing secret from that endpoint. Follow [Dodo's subscription guide](https://docs.dodopayments.com/developer-resources/subscription-integration-guide).
3. Put these values in the backend secret store or local gitignored `backend-py/.env`. Keep credentials out of frontend builds, logs, tickets and chat.

```dotenv
ENVIRONMENT=staging
DODO_ENVIRONMENT=test_mode
DODO_PAYMENTS_API_KEY=
DODO_WEBHOOK_KEY=
DODO_PRO_PRODUCT_ID=
PUBLIC_APP_URL=https://app.example.com
CORS_ALLOWED_ORIGINS=https://app.example.com
BILLING_COUNTRY_HEADER=
```

Set the frontend's `VITE_BASE_URL` to the HTTPS API origin. `PUBLIC_APP_URL` is the frontend origin with no path. Local test mode also accepts `http://localhost:5173`. Only set `BILLING_COUNTRY_HEADER` to `cf-ipcountry`, `x-vercel-ip-country`, or `cloudfront-viewer-country` if the ingress overwrites that header and prevents direct access to the origin.

4. Build and run the read-only preflight from the repository root. It validates configuration, product cadence and four quotes (US, India, UK and Japan). It creates no customer or checkout. Exit 0 means those checks passed, 1 means a check failed and 2 means beta is active. It cannot confirm that the webhook secret belongs to the configured endpoint.

```sh
docker compose build backend
docker compose run --rm --no-deps --entrypoint python backend -m src.billing_check
docker compose up -d --no-deps backend
```

5. Complete a hosted **test** payment with Dodo test details. Verify a signed webhook receives HTTP 204, a return to `/billing` shows Pro, a different account remains Free, and the portal shows the right customer. Repeat after declining, abandoning and retrying checkout, changing country, reloading the return URL, delaying or replaying the webhook, renewing, scheduling cancellation, and refunding the current period. Verify supported payment methods, the first renewal, final taxes and the post-tax receipt in each target market.

## Enforcement and recovery

- The authenticated server selects the product, quantity, return URLs, customer and reference. Checkout accepts only a country. The browser receives a hosted link. Qurate stores provider IDs and status, and never handles card numbers. Qurate sends the customer's email or bound customer ID, billing country, opaque checkout reference and cart to Dodo.
- A signed event prompts the API to read the current subscription and successful payment from Dodo. The return query string grants nothing. Customer, subscription, product, quantity, interval, paid dates and payment status must agree. A full refund of the current payment or an unresolved dispute removes Pro. Scheduled cancellation retains paid access through the verified period. Expired access falls back to Free.
- MongoDB stores account state and monthly counters separately for test and live modes. Unique sparse indexes prevent one checkout, customer or subscription from binding to multiple accounts. Redis serializes account updates and limits requests. Checkout retries use a [stable idempotency key](https://docs.dodopayments.com/api-reference/idempotency). Store production backups of the MongoDB billing collections.
- A successful prompt (including streaming), explicit summary or routine draft uses one request. Failed handlers release their reservations. Confirming a write uses no additional request. Usage carries through upgrades and downgrades and resets at 00:00 UTC on the first of each calendar month. This reset is independent of the renewal date. Counters expire after about 95 days.
- Use **Refresh plan** for a single account. Schedule `python -m src.billing_reconcile --limit 100` inside the backend environment every few minutes with a single worker. It refreshes the least recently checked subscriptions and recent incomplete checkouts, skipping records checked in the past hour. Adjust the batch size and frequency to capacity. It never creates a charge. Alert on nonzero exits in paid environments, failed webhooks, rising 503s, duplicate payment reports and paid users stuck on Free. Check Dodo event delivery and replay missed events before manually intervening.

## Release gate

The automated suite uses simulated Dodo responses, genuine local signatures and disposable database services. Run the [repository test commands](../README.md#-development) and the hosted sandbox scenarios above before accepting money. Verify public support, terms, privacy and refund policies, test backup restoration, provision reliable database and Redis services, and configure reconciliation and alerting.

Use separate live keys, product, webhook and HTTPS hosts with `ENVIRONMENT=production` and `DODO_ENVIRONMENT=live_mode`. Repeat the read-only checks against live configuration. Keep the deployment manifest and secret store in sync so a redeploy cannot reset the mode. Production refuses test-mode access. Switching to `disabled` makes every account unmetered and stops webhook processing. It **does not cancel existing subscriptions**. In an incident, block new checkouts at the ingress while keeping the webhook and portal reachable, then repair and reconcile.
