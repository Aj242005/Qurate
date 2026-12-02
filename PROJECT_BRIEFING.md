# Qurate Project Briefing

**Updated:** 2026-12-02
**Purpose:** Developer handoff for Qurate's current product, runtime flow, safeguards, and verification status.

## Product

The December 2026 reset removed all Qurate accounts and records from the configured cloud MongoDB and removed Qurate's local PostgreSQL, Redis, snapshot, backup, and proxy volumes. The fresh local services have been started again; no prior account or user data was restored. The frontend now has a 3D public landing, a plain product preview, focused workspace styling, and simpler account creation. Isolated team workspaces, owner/admin/member invitations, and role-limited member removal are implemented for the free beta. SMTP configuration is needed for automatic email delivery; without it owners copy an email-bound link. Billing, SSO, and self-service account deletion remain unimplemented. [PRODUCT.md](PRODUCT.md) and [DESIGN.md](DESIGN.md) record the active direction.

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

## Storage and trust boundaries

- **PostgreSQL:** one database and restricted role per user; stores user-managed tables, row audit, operation audit, and `qurate_internal.database_versions`.
- **MongoDB:** accounts, bounded chat history, schema/conversation retrieval metadata, and proposal/approved-query records. The configured cloud instance is used by the running application.
- **Redis:** auth/session/confirmation and schema-cache state. Database writes commit in PostgreSQL; Redis is not a write-behind buffer.
- **OpenRouter:** receives planning context and user prompts. It does not receive query result rows in the planning call; explicit summarization is a separate transfer.
- **SQL write scope:** supported commands are checked and sandboxed. This is not unrestricted arbitrary SQL. Destructive actions need user confirmation.

## Versions, audit, and recovery

- Each supported write/import stores an AES-GCM encrypted custom-format `pg_dump` of the database immediately before the mutation. The live database is the latest state; the snapshot preserves the prior state. Metadata links versions and records the actor, operation, target, statement hash, snapshot checksum, and size.
- Snapshot files are stored in the separate `pgsnapshots` Docker volume. `SNAPSHOT_ENCRYPTION_KEY` must be backed up securely; without it snapshots cannot be decrypted.
- Row-level changes and operation metadata are available from `GET /database-audit`. A user-facing version restore/rollback operation is **not implemented**.
- Docker Compose uses separate `pgdata`, `pgwal`, and `pgbackup` volumes. The backup sidecar runs as `postgres`, shares PostgreSQL's network namespace, and connects over loopback so it matches the local replication rule. Base backups run immediately and every 24 hours; the worker keeps seven days of base backups and eight days of WAL.
- The local volumes are on one host. They do not provide host-level disaster recovery until copied to a separate host or remote backup target. Per-write full snapshots also add latency and storage in proportion to database size and write frequency; there is no snapshot retention policy yet.

## Verification record

Verified locally on **2026-11-29**:

- Backend suite: **40 passed**, including retrieval failures, unsafe/hallucinated SQL, malformed model output, request misunderstanding, and the synthetic 1,000-record evaluation-report test.
- End-to-end flow: synthetic signup/login, model-backed query, SSE progress, confirmed insert/table creation, version metadata, CSV import, audit, saved-query approval/execution, and explicit summary.
- Frontend: `npm run build` and `npm run lint` passed.
- Runtime: backend OpenAPI, frontend dev server, and Caddy each returned HTTP 200. Postgres, Redis, and the snapshot worker were healthy. Cloud MongoDB passed a read-only ping.
- Recovery: two base-backup artifacts were present, backup checksums passed `pg_verifybackup`, an isolated copy started PostgreSQL, and WAL status showed archived segments with zero failures.
- The integration test used separate, disposable MongoDB/PostgreSQL/Redis/snapshot services and synthetic data; that test stack was removed after the run.

The repository has no browser-driven frontend test suite and no labeled 1,000-request live NL-to-SQL benchmark. The 1,000-case test exercises failure-report aggregation, not 1,000 live model requests. OpenRouter-backed integration calls require the configured credentials and may incur model usage.

## Key files

- `frontend/src/` — React routes, dashboard, chat, response rendering, and auth state.
- `backend-py/src/main.py` — API endpoints and write-confirmation/snapshot orchestration.
- `backend-py/agents/agent.py` — schema/history retrieval, OpenRouter plan generation, SQL checks, and result shaping.
- `backend-py/postgresdb/main_postgres.py` — database provisioning, role grants, row audit, and version ledger.
- `backend-py/snapshot-worker/` — internal snapshot creation/encryption worker.
- `backend-py/tests/` and `backend-py/evals/` — backend regression, integration, and failure-report tests.
- `docker-compose.yml` — local services, database backup/WAL services, volumes, and service wiring.
- `README.md` — setup, API, security, and test commands.
