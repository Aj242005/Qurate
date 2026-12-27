# Qurate Project Briefing

**Updated:** 2026-12-02
**Purpose:** Developer handoff for Qurate's current product, runtime flow, safeguards, and verification status.

## Product

The December 2026 reset removed all Qurate accounts and records from the configured cloud MongoDB and removed Qurate's local PostgreSQL, Redis, snapshot, backup, and proxy volumes. The fresh local services have been started again; no prior account or user data was restored. The public site pairs a blue cloud illustration with a working chart and table demo. Sign-in, registration and the dashboard share the same type system and light and dark workspace colors. Isolated team workspaces, owner/admin/member invitations, and role-limited member removal are implemented for the free beta. SMTP configuration is needed for automatic email delivery; without it owners copy an email-bound link. Checkout stays disabled during the free beta. SSO and self-service account deletion remain future work. [PRODUCT.md](PRODUCT.md) and [DESIGN.md](DESIGN.md) record the active direction.

Qurate serves analysts and the teammates who need to understand their data without writing SQL. It accepts natural-language or voice questions and returns text, tables, or charts; users can import spreadsheet data, create tables, and request an explanation of a result. The frontend is a React/Vite SPA. FastAPI provides the backend API.

## Runtime and data flow

```mermaid
flowchart LR
    User[Browser / React app] -->|REST and SSE, access token| API[FastAPI]
    API --> Auth[JWT validation]
    Auth --> Redis[Redis: refresh state, sessions, confirmations, schema cache]
    API --> Mongo[MongoDB: accounts, workspaces, invitations, chat, retrieval metadata, saved-query proposals]
    API -->|schema + selected conversation context + prompt| LLM[OpenRouter model from OPENROUTER_MODEL]
    API -->|authorized workspace role| PG[(PostgreSQL personal or team database)]
    API -->|before each supported write| Snap[Snapshot worker]
    Snap -->|AES-GCM encrypted pg_dump| Volume[(pgsnapshots volume)]
    API -->|confirmed mutation + audit + version| PG
    PG -->|read-only query result| API
    API --> User
    User -->|explicit summarize action| API
    API -->|selected result, size-limited| LLM
    PG --> WAL[(WAL archive volume)]
    Backup[postgres-backup sidecar] -->|daily base backup over loopback| PG
    Backup --> Base[(pgbackup volume)]
```

### Request behavior

1. Protected API routes authenticate the access token and verify that its account still exists in cloud MongoDB. A selected team workspace is resolved only after membership verification; otherwise the request uses the personal database. Redis is used for refresh-token state, user-session entries, one-use write confirmations, and cached schema context.
2. The planner retrieves the user's public schema and relevant conversation context. Schema and history are reduced before they are included in the OpenRouter planning request. The selected model is configured through `OPENROUTER_MODEL`.
3. Generated SQL is scanned for unsafe signatures and parsed/validated before it reaches PostgreSQL. Reads are restricted to known public tables, run read-only, have a row limit, and use a statement timeout.
4. Supported writes require a one-use confirmation. The backend revalidates the exact pending SQL, takes a pre-change snapshot, and commits the write plus operation/version ledger rows in a PostgreSQL transaction. Spreadsheet imports also snapshot before table creation and insertion.
5. Query results go to the frontend and the user's MongoDB chat history; they are not sent to the SQL-planning call. A separate user-triggered summary sends only the selected result to OpenRouter, within endpoint size limits.

## Plans and payments

The [billing guide](docs/billing.md) covers the price analysis, rollout and operational checks. Both plans include team workspaces. The proposed monthly allowances are 30 AI requests on Free and 500 on Pro. Pro is ₹499 per person in India and US$12 elsewhere before local conversion and applicable tax. Beta remains unmetered.

The server owns the product, regional quote and account identity. Dodo hosts checkout and the subscription portal. Signed events and authenticated refreshes trigger an independent provider lookup. A successful payment covering the current subscription period is required for Pro. MongoDB records per-user state and monthly usage, with separate test and live collections. Redis serializes account changes and caches quotes. A scheduled reconciliation command can recover missed events.

## Storage and trust boundaries

- **PostgreSQL:** one database and restricted role per user; stores user-managed tables, row audit, operation audit, and `qurate_internal.database_versions`.
- **MongoDB:** accounts, bounded chat history, schema/conversation retrieval metadata, and proposal/approved-query records. The configured cloud instance is used by the running application.
- **Redis:** auth/session/confirmation and schema-cache state. Database writes commit in PostgreSQL; Redis is not a write-behind buffer.
- **OpenRouter:** receives planning context and user prompts. It does not receive query result rows in the planning call; explicit summarization is a separate transfer.
- **SQL write scope:** the checked single-statement path covers table/view creation and removal, insert/update/delete, single-table truncate, and single-column add/drop. It accepts database-side current date/time values. The model sees retrieved schema, but deterministic validation uses the complete live schema so a missed column cannot invalidate a legitimate write. Server administration, external access, and unsupported statements remain blocked; the selected user/team database is the boundary. Every write needs confirmation. Whole-table deletion or dropping a table/view additionally requires a short-lived Resend code sent to the owner. Owners manage base tables. Admins and members connect through separate PostgreSQL logins and assigned one-table views; admin grants to members are limited to columns in the admin's own scope. No row-level filtering exists yet.
- **Prompted dashboards:** a natural-language request to create a dashboard saves a validated, read-only SQL query and presentation choice in MongoDB. The dashboard view reruns it against current permissions and live PostgreSQL data. The first version supports one chart or table per dashboard.
- **Planner resilience and latency:** writes receive the complete columns of a matched table; an invalid insert/update column triggers one correction attempt using only that table's full schema. Small one-table workspaces and short conversations bypass unnecessary embedding calls. SSE reports actual schema, context, model, validation, and execution/review stages.

## Versions, audit, and recovery

- Each supported write/import stores an AES-GCM encrypted custom-format `pg_dump` of the database immediately before the mutation. The live database is the latest state; the snapshot preserves the prior state. Metadata links versions and records the actor, operation, target, statement hash, snapshot checksum, and size.
- Snapshot files are stored in the separate `pgsnapshots` Docker volume. `SNAPSHOT_ENCRYPTION_KEY` must be backed up securely; without it snapshots cannot be decrypted.
- Row-level changes and operation metadata are available from `GET /database-audit`. A user-facing version restore/rollback operation is **not implemented**.
- Docker Compose uses separate `pgdata`, `pgwal`, and `pgbackup` volumes. The backup sidecar runs as `postgres`, shares PostgreSQL's network namespace, and connects over loopback so it matches the local replication rule. Base backups run immediately and every 24 hours; the worker keeps seven days of base backups and eight days of WAL.
- The local volumes are on one host. They do not provide host-level disaster recovery until copied to a separate host or remote backup target. Per-write full snapshots also add latency and storage in proportion to database size and write frequency; there is no snapshot retention policy yet.

## Verification record

### Local SaaS checks on 2026-12-28

- The full disposable backend suite passed 203 tests, including the synthetic OpenRouter flow, workspace access controls and shared usage accounting. The credential-free run passed 202 of those tests, excluding the live model flow.
- Chrome passed 22 Playwright cases for plans, currency formatting, mobile layout, session expiry, return from checkout, delayed confirmation, errors and portal navigation. Frontend lint and the production build passed.
- The running beta returned INR and USD list prices and dated GBP and JPY estimates. An anonymous billing account request returned HTTP 401. The Dodo preflight and recovery command both reported disabled mode.
- The tests simulated Dodo HTTP responses. Real Dodo checkout, signatures from a hosted sandbox payment, live payouts and the hosted CI workflow remain unverified. See the [launch checks](docs/billing.md).

### Earlier verification

Verified locally on **2026-11-29**:

- Backend suite: **68 passed** in the disposable Docker test environment, including retrieval failures, unsafe/hallucinated SQL, malformed model output, request misunderstanding, natural-language INSERT, owner email-code approval, saved dashboards, and the synthetic 1,000-record evaluation-report test.
- End-to-end flow: synthetic signup/login, model-backed query, SSE progress, confirmed insert/table creation, version metadata, CSV import, audit, saved-query approval/execution, and explicit summary.
- Frontend: `npm run build` and `npm run lint` passed.
- Runtime: backend OpenAPI, frontend dev server, and Caddy each returned HTTP 200. Postgres, Redis, and the snapshot worker were healthy. Cloud MongoDB passed a read-only ping.
- Recovery: two base-backup artifacts were present, backup checksums passed `pg_verifybackup`, an isolated copy started PostgreSQL, and WAL status showed archived segments with zero failures.
- The integration test used separate, disposable MongoDB/PostgreSQL/Redis/snapshot services and synthetic data; that test stack was removed after the run.

The SaaS regression workflow adds Playwright browser tests, a frontend build and lint, and backend tests with disposable services. Provider responses are simulated for billing. A hosted Dodo sandbox purchase and signed event remain launch checks. There is no labeled 1,000-request live NL-to-SQL benchmark. The 1,000-case test exercises failure-report aggregation, not 1,000 live model requests. OpenRouter-backed integration calls require the configured credentials and may incur model usage.

## Key files

- `backend-py/src/billing.py` and `dodo.py` implement quotas, subscriptions, provider requests and webhook verification.
- `backend-py/src/billing_check.py` validates the catalog. `billing_reconcile.py` refreshes stale subscriptions.
- `frontend/src/pages/Pricing.tsx` serves public pricing and signed-in billing.

- `frontend/src/` — React routes, dashboard, chat, response rendering, and auth state.
- `backend-py/src/main.py` — API endpoints and write-confirmation/snapshot orchestration.
- `backend-py/agents/agent.py` — schema/history retrieval, OpenRouter plan generation, SQL checks, and result shaping.
- `backend-py/postgresdb/main_postgres.py` — database provisioning, role grants, row audit, and version ledger.
- `backend-py/snapshot-worker/` — internal snapshot creation/encryption worker.
- `backend-py/tests/` and `backend-py/evals/` — backend regression, integration, and failure-report tests.
- `docker-compose.yml` — local services, database backup/WAL services, volumes, and service wiring.
- `README.md` — setup, API, security, and test commands.
