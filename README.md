<div align="center">

<img src="frontend/public/favicon.svg" alt="Qurate Logo" width="80" />

# Qurate

### ⚡ AI-Powered Database Intelligence

*Query your data in natural language. Get instant tables, graphs, and insights — no SQL required.*

[![React](https://img.shields.io/badge/React-19-61DAFB?style=for-the-badge&logo=react&logoColor=white)](https://react.dev)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.8-3178C6?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org)
[![TailwindCSS](https://img.shields.io/badge/Tailwind-4.0-38BDF8?style=for-the-badge&logo=tailwindcss&logoColor=white)](https://tailwindcss.com)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)](https://postgresql.org)
[![MongoDB](https://img.shields.io/badge/MongoDB-Atlas-47A248?style=for-the-badge&logo=mongodb&logoColor=white)](https://mongodb.com)
[![Redis](https://img.shields.io/badge/Redis-7-DC382D?style=for-the-badge&logo=redis&logoColor=white)](https://redis.io)

---

**Qurate** transforms how you interact with your databases. Ask questions in plain English, Hindi, Telugu, Punjabi, or any of 12+ languages — and get instant responses as formatted text, sortable tables, or beautiful charts.

[Getting Started](#-getting-started) · [Features](#-features) · [Architecture](#-architecture) · [Project Briefing](PROJECT_BRIEFING.md) · [Testing](#testing) · [API Reference](#-api-reference) · [Contributing](#-contributing)

</div>

---

## Working with tables and chats

Open **Tables** to see the tables and views available to your workspace role. Search names or columns, zoom the map and follow declared foreign keys. Open a table to page through its rows, sort a column, search across rows or download the current preview page as CSV. Long values are shortened in the preview and block export of that page.

Use **Show chat** to continue your current conversation beside the table. On a narrow screen, switch between the two views. The table name above the composer tells you which schema Qurate will use. Clear it or choose **Full chat** to work across tables again. Previews use a read-only database connection and send no rows to the planner.

**New Chat** starts a separate conversation. The first question saves it in MongoDB. Search titles in the sidebar and use the edit button to rename or delete one chat. Each chat retains up to 200 messages and opens the latest 30 first. Older personal and owner history appears as **Earlier conversation**. Member chats are scoped to their assigned access. A change in access can hide previous conversations.

Greetings, listing tables, straightforward row counts and previews, and basic requests like “help me track my todos” can bypass model planning. Database changes still require validation and confirmation. For other prompts, the planner receives the relevant schema and user questions from this chat. When diagnosing latency, compare the stream's connection, schema, planning, validation and execution events.

## 🎯 Overview

Qurate is a full-stack AI platform that bridges the gap between natural language and SQL. Built for analysts, developers, and non-technical users alike, it provides:

**Current state (December 2026):** Personal accounts and isolated team databases are implemented. Owners assign admins and members access to selected tables and columns; admins can assign members only a subset of their own access. Each non-owner works through a separate PostgreSQL login and generated updatable views, with no direct access to the original tables. Team access is free during beta. Automatic invitation delivery needs SMTP configuration; otherwise the app supplies a copyable link. Qurate includes a Free and Pro billing flow for individuals. Checkout is disabled during beta. See [pricing, Dodo setup and launch checks](docs/billing.md). SSO is still pending. The active decisions are recorded in [PRODUCT.md](PRODUCT.md) and [DESIGN.md](DESIGN.md).

For automatic team invitations, configure `PUBLIC_APP_URL`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, and optionally `SMTP_USERNAME` and `SMTP_PASSWORD` in the backend environment. Without SMTP, the workspace manager produces a link bound to the invitee's email address. The invitee signs in or signs up with that address and accepts the link within seven days.

For destructive SQL approval, configure `RESEND_API_KEY` and `RESEND_FROM_EMAIL` with a verified sender. The default `resend.dev` sender supports [testing only](https://resend.com/docs/knowledge-base/403-error-resend-dev-domain). For other recipients, verify a domain and use a sender address on it. Dropping a table or view, truncating a table, or deleting every row requires a six-digit code emailed to the workspace owner (or to the account owner in a personal workspace). Codes expire after five minutes and allow five attempts. If Resend is unconfigured or unavailable, those actions fail closed. Filtered deletes and other writes still require review and confirmation.

Ask “create a dashboard of sales by quarter” to save a chart or table from a validated read query. The Dashboards view reruns the saved query under the current user's workspace permissions; returned rows are not copied into the saved dashboard record. A dashboard currently contains one result. Charts can also be requested without saving a dashboard.

- **Conversational Database Queries** — Ask questions like "Show me top 10 customers by revenue" and get structured results
- **Multi-Modal Responses** — Every answer is rendered as the best-fit format: text, interactive tables, or auto-generated charts
- **Cross-Language Voice Input** — Speak your queries in English, Hindi, Telugu, Punjabi, Tamil, Bengali, and more
- **Sandboxed Execution** — Each user gets an isolated PostgreSQL database, ensuring data security and privacy
- **Excel-to-Database** — Upload `.xlsx`/`.csv` files to instantly create queryable database tables

---

## ✨ Features

<table>
<tr>
<td width="50%">

### 🧠 AI-Powered Pipeline
- Natural language → structured read-query plan via **OpenRouter**
- Deterministic PostgreSQL SQL parsing and read-only execution
- Friendly response starter with direct table or graph results
- On-demand table and graph summaries
- Conversation memory via MongoDB for contextual follow-ups

</td>
<td width="50%">

### Interface
- **Split-screen landing page** with an illustrated cloud scene and an interactive SQL workflow
- **Dark/Light mode** with persistent theme toggle
- **Working chart/table preview** with labeled example data
- **Focused dashboard** and simplified account forms

</td>
</tr>
<tr>
<td width="50%">

### 🎙️ Voice & Language
- **Web Speech API** for speech-to-text input
- **12+ languages**: English, Hindi, Punjabi, Telugu, Tamil, Bengali, Marathi, Gujarati, Kannada, Malayalam, Urdu, French
- **Text-to-Speech** playback for assistant responses

</td>
<td width="50%">

### 🔐 Security & Auth

Existing users can sign in with a password or a one-time email code. **Forgot password?** requests a separate reset code. A reset changes the password, signs out existing sessions and requires a fresh sign-in. Email codes are an alternative sign-in method, not a mandatory second factor.

Set `RESEND_API_KEY` and `RESEND_FROM_EMAIL` on the API server. [Verify a sending domain in Resend](https://resend.com/domains) before general release. The [test sender](https://resend.com/docs/knowledge-base/403-error-resend-dev-domain) can reach only the address associated with the Resend account. Change the sender in local and Vercel production settings, then restart or redeploy the API.

Codes last ten minutes and allow five attempts. Resending after 60 seconds replaces the previous challenge. The API limits sends by email and IP and returns the same response for existing and unknown addresses. MongoDB stores keyed digests and expiring counters. Email sign-in, password recovery and destructive SQL approvals have separate checks.
- **JWT-based** authentication with access + refresh tokens
- **Sandboxed PostgreSQL** databases per user
- Deterministic query validation; destructive table changes require user confirmation
- Auto token refresh on 410 responses

</td>
</tr>
</table>

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         FRONTEND                                │
│  React 19 · Vite 8 · TailwindCSS 4 · Redux Toolkit · Recharts │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────────┐   │
│  │ Landing  │  │  Auth    │  │ Pricing  │  │  Dashboard   │   │
│  │  Page    │  │Login/Sign│  │  Page    │  │ Chat + Voice │   │
│  └──────────┘  └──────────┘  └──────────┘  └──────────────┘   │
│                          │ native fetch                         │
└──────────────────────────┼──────────────────────────────────────┘
                           │
                    ┌──────▼──────┐
                    │   FastAPI   │
                    │  Port 1008  │
                    └──────┬──────┘
                           │
     ┌─────────────────────┼──────────────────────┐
     │            │                │               │
┌────▼─────┐ ┌───▼────────┐ ┌─────▼──────┐ ┌─────▼──────┐
│  Redis   │ │  MongoDB   │ │ PostgreSQL │ │ OpenRouter │
│  Cache   │ │  Atlas     │ │  Sandboxes │ │  Env Model │
│          │ │            │ │            │ │            │
│ • Tokens │ │ • Users    │ │ • Per-user │ │ • SQL Gen  │
│ • User   │ │ • Chat Hist│ │   isolated │ │ • Security │
│   cache  │ │ • Accounts │ │   databases│ │ • Formatter│
└──────────┘ └────────────┘ └────────────┘ └────────────┘
```

### Request and data flow

1. The React client sends requests to FastAPI. Protected routes validate the access token; Redis stores refresh-token state, user-session cache entries, one-use write confirmations, and cached schema context.
2. For a chat request, the backend opens the selected personal/team database. An owner sees the public schema; an admin or member connects with a separate PostgreSQL login that sees only assigned views and columns. OpenRouter receives only that visible schema, relevant conversation context, and the user's prompt.
3. SQL token scanning and SQL AST validation run before execution. Reads run in a read-only transaction with a row limit and timeout. Results are returned to the frontend and persisted in the user's MongoDB chat history; they are not sent to the SQL-planning call.
4. A supported write is shown for confirmation. The one-use confirmation is checked again, the backend snapshots the user's database, then commits the write, audit record, and version record in one PostgreSQL transaction. Excel/CSV imports use the same snapshot-and-version path.
5. The frontend renders text, tables, or charts. A summary is a separate user action; only then is the selected result sent to OpenRouter, subject to request size limits.

Redis is an auth/schema cache, not a write-behind buffer. PostgreSQL commits are synchronous. MongoDB holds accounts, recent chat history, retrieval metadata, and saved-query proposals.

### Tech Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| **Frontend** | React 19, Vite 8, TypeScript 5.8 | SPA with component architecture |
| **Styling** | TailwindCSS 4, Shadcn UI | Utility-first CSS with premium components |
| **Animations** | Framer Motion (motion/react) | Page transitions, micro-interactions |
| **Charts** | Recharts | Interactive data visualization |
| **State** | Redux Toolkit | Auth, chat, and UI state management |
| **API** | Native `fetch` wrapper | Auto token refresh, typed endpoints |
| **Backend** | Python 3.12, FastAPI | Async REST API |
| **AI** | OpenRouter | Query planning and user-requested result summaries |
| **Auth DB** | MongoDB Atlas | User accounts, chat history, sessions |
| **Cache** | Redis 7 | Refresh token store, user session caching |
| **User DB** | PostgreSQL 16 | Per-user sandboxed databases |
| **Packages** | pnpm (frontend), uv (backend) | Fast, disk-efficient package managers |

---

## 🚀 Getting Started

### Prerequisites

- **Node.js** ≥ 20 and **pnpm** (`npm i -g pnpm`)
- **Python** ≥ 3.12 and **uv** (`pip install uv`)
- **PostgreSQL** 16+ running locally
- **Redis** 7+ running locally (`redis-server`)
- **MongoDB** connection (Atlas or local)
- **OpenRouter API Key and model name**

For the container stack, configure `backend-py/.env`, then run `docker compose up -d --build`. PostgreSQL is exposed only on `127.0.0.1:55432`; the API uses port 1008. The Caddy HTTPS proxy is optional: run `docker compose --profile proxy up -d` when ports 80 and 443 are available. The default stack does not bind those ports.

### 1. Clone the Repository

```bash
git clone https://github.com/your-username/Qurate.git
cd Qurate
```

### 2. Backend Setup

```bash
cd backend-py

# Create virtual environment and install dependencies
uv venv
uv pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your actual credentials:
#   MONGO_URI, OPENROUTER_API_KEY, OPENROUTER_MODEL, POSTGRES_USER, POSTGRES_PASSWORD, etc.

# Start the server
uvicorn src.main:server --port 1008 --reload
```

### 3. Frontend Setup

```bash
cd frontend

# Install dependencies
pnpm install

# Start dev server
pnpm dev
```

### 4. Open the App

Navigate to **http://localhost:5173** — sign up, and you'll be redirected to the AI dashboard.

---

## 📁 Project Structure

```
Qurate/
├── frontend/                    # React SPA
│   ├── public/
│   │   └── favicon.svg          # Qurate grid mark
│   ├── src/
│   │   ├── components/
│   │   │   ├── dashboard/       # Chat, Sidebar, Voice, Excel Upload
│   │   │   ├── landing/         # Hero, MacbookScroll, Features, Stats
│   │   │   ├── ui/              # GlassCard, GradientButton, ThemeToggle
│   │   │   ├── Navbar.tsx       # Responsive public navigation
│   │   │   └── ProtectedRoute.tsx
│   │   ├── lib/
│   │   │   ├── api.ts           # Native fetch wrapper with auto-refresh
│   │   │   └── utils.ts         # cn() helper
│   │   ├── pages/
│   │   │   ├── Landing.tsx      # Hero + scroll + features + stats + CTA
│   │   │   ├── Login.tsx        # Glassmorphic login form
│   │   │   ├── SignUp.tsx       # Full registration form
│   │   │   ├── Pricing.tsx      # Regional pricing and account billing
│   │   │   └── Dashboard.tsx    # AI chat interface
│   │   ├── store/
│   │   │   ├── store.ts         # Redux store config
│   │   │   ├── authSlice.ts     # Login/signup/logout
│   │   │   ├── chatSlice.ts     # Messages, prompt, history
│   │   │   └── uiSlice.ts      # Theme, sidebar, voice language
│   │   ├── types/
│   │   │   └── speech.d.ts      # Web Speech API declarations
│   │   ├── App.tsx              # Routes
│   │   ├── main.tsx             # Entry point + Provider
│   │   └── index.css            # Design system + theme variables
│   ├── package.json
│   ├── vite.config.ts
│   └── tsconfig.app.json
│
├── backend-py/                  # FastAPI server
│   ├── src/
│   │   └── main.py              # Routes: login, signup, prompt, upload-excel
│   ├── agents/
│   │   └── agent.py             # OpenRouter planning, SQL validation, result shaping
│   ├── decorators/
│   │   └── auth.py              # JWT authentication decorator
│   ├── models/                  # Pydantic models & response helpers
│   ├── mongodb/                 # MongoDB client (users, chat history)
│   ├── redisdb/                 # Redis client (token store, session cache)
│   ├── postgresdb/              # PostgreSQL client (sandboxed DBs)
│   ├── utils/                   # JWT, password hashing
│   ├── requirements.txt
│   └── .env
│
└── README.md
```

---

## 📡 API Reference

### Public Routes

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/sign-up` | Register a new user (creates sandbox DB) |
| `POST` | `/login` | Authenticate and receive JWT tokens |
| `GET` | `/auth/email/status` | Check whether email delivery is configured, testing or unavailable |
| `POST` | `/auth/email/request` | Request a login or reset code with email and purpose |
| `POST` | `/auth/email/verify` | Exchange email, challenge ID and login code for a session |
| `POST` | `/auth/email/reset` | Submit email, challenge ID, reset code and new password |
| `POST` | `/refresh` | Exchange refresh token for new access token |
| `GET` | `/billing/catalog` | Billing mode, countries and per-user limits |
| `GET` | `/billing/quote?country=IN` | Proposed beta price or provider quote in minor units |

`POST /billing/webhook` is reserved for signed Dodo events. The API verifies the original payload before looking up the current subscription and successful charge.

### Authenticated Routes

> All require `accesstoken` header

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/billing/me` | Account plan, usage, renewal and available actions |
| `POST` | `/billing/checkout` | Request hosted Pro checkout for a billing country |
| `POST` | `/billing/portal` | Open the current user's subscription portal |
| `POST` | `/billing/sync` | Recheck this account directly with Dodo |
| `POST` | `/prompt2query` | Send natural language → get text/table/graph |
| `GET` | `/chats` | List titles, IDs and activity for the current user and workspace |
| `GET` | `/chat-history?limit=30` | Read messages with `X-Chat-Id` (32 lowercase hexadecimal characters or `legacy`) |
| `PUT` | `/chat-history` | Rename one chat with a JSON `title` |
| `DELETE` | `/chat-history` | Delete one chat and its conversation vectors |
| `GET` | `/tables` | List visible sources, columns and declared relationships |
| `POST` | `/tables/preview` | Browse a table using `table`, `search`, `sort`, `descending` and `offset` |
| `POST` | `/upload-excel` | Upload `.xlsx`/`.csv` to create a DB table |
| `GET` | `/workspaces/{id}/access-options` | List tables and columns the owner/admin may grant |
| `PUT` | `/workspaces/{id}/members/{user_id}/access` | Replace a lower-level member's table/column assignments |

### Response Shapes

Every `/prompt2query` response includes a `data` field with one of three types:

```json
// Text response
{ "type": "text", "response": "Your database has 3 tables." }

// Table response
{
  "type": "table",
  "response": {
    "columns": ["name", "age", "city"],
    "rows": [["Alice", 30, "NYC"], ["Bob", 25, "SF"]]
  }
}

// Graph response
{
  "type": "graph",
  "response": {
    "x": ["Jan", "Feb", "Mar"],
    "y": [100, 150, 200],
    "x_label": "Month",
    "y_label": "Revenue"
  }
}
```

---

## 🎨 Design System

### Brand Colors

| Token | Value | Usage |
|-------|-------|-------|
| `--q-purple` | `#863bff` | Primary brand, CTAs, gradients |
| `--q-purple-deep` | `#7e14ff` | Hover states, accents |
| `--q-cyan` | `#47bfff` | Secondary brand, chart accents |

### Visual Effects

- **Glassmorphism** — `.glass` and `.glass-strong` utility classes
- **Glow Effects** — `.glow-purple` and `.glow-cyan` for hover states
- **Text Gradient** — `.text-gradient` for the brand purple→cyan gradient
- **Mesh Background** — `.bg-gradient-mesh` for ambient radial gradients
- **Shimmer Loading** — `.shimmer` for skeleton loading states

### Theme Toggle

The app supports **dark** and **light** modes:
- Persisted in `localStorage` as `qurate_theme`
- Toggled via the sun/moon icon in the navbar or sidebar
- CSS variables swap automatically via the `.dark` class on `<html>`

---

## 🎙️ Voice Input

Qurate supports cross-language voice queries via the Web Speech API:

| Language | Code | Language | Code |
|----------|------|----------|------|
| English | `en-US` | Hindi | `hi-IN` |
| Punjabi | `pa-IN` | Telugu | `te-IN` |
| Tamil | `ta-IN` | Bengali | `bn-IN` |
| Marathi | `mr-IN` | Gujarati | `gu-IN` |
| Kannada | `kn-IN` | Malayalam | `ml-IN` |
| Urdu | `ur-IN` | French | `fr-FR` |

The language picker is accessible via the **🌐** button next to the microphone in the chat input.

---

## 🔒 Security Model

1. **JWT Authentication** — Short-lived access tokens (60 min) + long-lived refresh tokens (7 days)
2. **Redis Token Store** — Refresh tokens are stored in Redis hashes (`refresh:{email}`) with 7-day TTL; tokens can be individually invalidated without affecting other sessions
3. **User Session Cache** — Authenticated user details are cached in Redis (`user:{email}`) for 30 minutes, reducing MongoDB reads on every request
4. **Database Roles** — Personal accounts and team owners use dedicated non-superuser PostgreSQL roles. Every non-owner team member has a separate login and a view schema containing only assigned columns. The admin credential provisions roles and views and records confirmed writes; it does not expose base tables to member queries.
5. **Query Gate** — Reads are parsed, limited to the caller's visible tables or views, capped, and run read-only with a timeout
6. **Deterministic Write Gate** — Table and view creation, inserts, filtered updates, row deletion, single-table truncation, table/view removal, and single-column additions/removals require a short-lived, one-use confirmation. SQL is checked before execution with token-level boundary scans and SQL AST validation. Server administration, external access, and unsupported statements remain rejected; each account is confined to its selected database.

For inserts and updates, Qurate sends the complete schema of a matched table to the planner. If the model names a nonexistent column, the backend checks the complete target schema and makes one targeted correction attempt. `CURRENT_DATE` and `CURRENT_TIMESTAMP` are permitted as database-side values. The dashboard shows actual SSE stages, including selected schema, OpenRouter planning, validation, and read execution or confirmation preparation.

Small one-table workspaces and short conversations skip vector embedding calls; larger schemas and histories still use retrieval. This avoids extra model-provider round trips for common first-use requests.

Workspace roles govern invitations and member removal. Owners can grant any public base-table columns to admins or members; admins can grant members only columns they can already access. Unassigned members see no team tables. Generated one-table views are auto-updatable, so allowed rows can be inserted, updated, or deleted when the underlying table constraints permit. Base tables, imports, schema changes, audit logs, and saved routines remain owner-only. There is no row-level filtering yet. PostgreSQL server commands and external-access functions remain outside the workspace SQL boundary.
7. **Versioned Database Changes** — Before each confirmed write or Excel/CSV import, the backend creates an encrypted full-database snapshot. The mutation, operation audit entry, and version-ledger entry commit together in PostgreSQL. If snapshot creation fails, the write does not run. `GET /database-audit` returns the latest 100 row changes, operations, and version metadata.
8. **PostgreSQL Recovery** — Docker Compose enables WAL archiving to a dedicated volume and runs a daily compressed base backup, retaining seven days of base backups and eight days of WAL files. These cluster backups are separate from per-user change snapshots.
9. **Context Retrieval** — Schema metadata and recent conversation turns are embedded and searched per database/user; only the top 20 schema matches and top five relevant conversation turns are included in SQL planning
10. **Result Data Handling** — Query result rows are returned to the frontend and retained in that user's Mongo chat history; they are not placed in Redis or sent to the SQL-planning model. Explicit summarization sends the selected result to OpenRouter only after the user requests it.

The model can draft named read-only routines through `POST /procedure-proposals`. Drafts must be reviewed with `PROCEDURE_ADMIN_TOKEN` through `GET /admin/procedure-proposals` and the admin approve/reject routes; an approved routine can be revoked. Users can list and run only their own approved routines through `/procedures`. These are saved, revalidated SELECT queries in MongoDB, not PostgreSQL `CREATE PROCEDURE` objects. Per-user database roles cannot create routines or other schema objects.

Redis remains a schema/auth/confirmation cache; database changes commit directly in PostgreSQL transactions. Query-result rows are not write-behind buffered. MongoDB stores a bounded recent chat history and scoped vector metadata. The PostgreSQL provisioning account must be able to create roles/databases and transfer ownership of existing user objects; the Compose default `postgres` account has those privileges.

### Per-user Database Versions

Each committed supported write/import links to the previous committed version in `qurate_internal.database_versions`. Its referenced snapshot is the complete database state immediately before that write, stored as an AES-GCM encrypted custom-format `pg_dump` in the separate `pgsnapshots` Docker volume. The version ledger keeps the encrypted snapshot path, SHA-256 checksum, byte size, operation, actor, and statement hash. Snapshot encryption uses `SNAPSHOT_ENCRYPTION_KEY` (a URL-safe Base64-encoded 32-byte key); keep a protected backup of this key or the snapshots cannot be decrypted.

These snapshots preserve prior states alongside the current live database. They are not yet exposed as a user-facing restore/rollback feature. Full snapshots are produced before each write, so snapshot time and storage grow with database size and write frequency. Monitor the `pgsnapshots` volume and add a retention/restore policy before using this design for large production databases.

### PostgreSQL Backup and Recovery

The Compose deployment stores PostgreSQL data, archived WAL, and base backups in separate local Docker volumes (`pgdata`, `pgwal`, and `pgbackup`). The backup worker runs as the `postgres` user, shares PostgreSQL's network namespace, and connects over loopback to satisfy the local replication rule. It takes a base backup immediately after PostgreSQL becomes healthy and then every 24 hours, prunes backups older than seven days, and prunes archived WAL older than eight days. These volumes are on the same host; copy them or use a remote backup target for host-level disaster recovery.

Check backup and archive status:

```sh
docker compose logs postgres-backup
docker compose exec postgres sh -c 'psql -U "$POSTGRES_USER" -d postgres -c "SELECT archived_count, failed_count, last_archived_wal, last_archived_time FROM pg_stat_archiver;"'
```

Before restoring, stop the backend and PostgreSQL services and preserve the current volumes. Restore requires a PostgreSQL 16 data directory from one `pg_basebackup` snapshot plus the archived WAL files that follow it; configure `restore_command` to copy WAL segments from the archive volume and create `recovery.signal` in the restored data directory. Set a `recovery_target_time` when point-in-time recovery is needed, then start PostgreSQL and verify the recovered database before reconnecting the backend. Do not delete or recreate the Docker volumes as a recovery step.

---

## 📊 Chat Response Types

The dashboard renders three distinct response types inline:

### Text
Plain conversational responses, clarifications, and status messages. Includes a **🔊 speaker button** for text-to-speech playback.

### Table
Sortable, scrollable data tables with alternating row colors. Click column headers to sort ascending/descending.

### Graph
Auto-generated bar charts using Recharts with brand gradient fills. The AI automatically selects the best chart type based on the data shape.

## Screenshots

Current landing page (December 2026, browser capture):

![Qurate landing page with an illustrated cloud computer and interactive workflow](docs/screenshots/landing-2026.png)

[Proposed regional prices](docs/billing.md) during the free beta, with India selected.

![Qurate Free and Pro plans for India](docs/screenshots/pricing.png)

The dashboard screenshots show the current interface with synthetic sales data supplied through a mock chat history.

<table>
  <tr>
    <th>Table response</th>
    <th>Graph response</th>
    <th>Text response</th>
  </tr>
  <tr>
    <td><img src="docs/screenshots/table-response.png" alt="Qurate dashboard showing a quarterly sales table" width="100%" /></td>
    <td><img src="docs/screenshots/graph-response.png" alt="Qurate dashboard showing a quarterly sales bar graph" width="100%" /></td>
    <td><img src="docs/screenshots/text-response.png" alt="Qurate dashboard showing a plain-language sales summary" width="100%" /></td>
  </tr>
</table>

---

## 🛠️ Development

### Testing

Run the frontend checks from `frontend/`:

```bash
pnpm run build
pnpm run lint
pnpm exec playwright install chromium
pnpm run test:browser
```

Run all backend tests against disposable Postgres, Redis, MongoDB, and snapshot-worker services. Build the backend image first; the integration test uses synthetic records and makes OpenRouter calls only when the credentials in `backend-py/.env` are configured.

```bash
docker compose build backend
docker compose -p qurate-tests -f backend-py/tests/docker-compose.yml --profile test run --rm test-runner
docker compose -p qurate-tests -f backend-py/tests/docker-compose.yml down -v --remove-orphans
```

The suite covers SQL safety, retrieval fallbacks, malformed or hallucinated plans, misunderstanding detection, evaluation reporting over 1,000 synthetic records, and the end-to-end auth/query/write/snapshot/import/audit/procedure/summary flow. Billing tests exercise actual MongoDB and Redis, locally signed events and simulated Dodo responses. Playwright covers mobile and desktop pricing, authentication, checkout, delayed payment confirmation and portal navigation. The 1,000 records test reporting only. The [release checklist](docs/billing.md#release-gate) covers the separate hosted payment tests. The test stack uses a dedicated project name and must not point at production databases.

### Frontend Scripts

```bash
pnpm dev          # Start Vite dev server (HMR)
pnpm build        # TypeScript check + production build
pnpm preview      # Preview production build locally
```

### Backend Scripts

```bash
uvicorn src.main:server --port 1008 --reload    # Dev with hot reload
python start.py                                  # Production start
```

### Environment Variables

Create a `.env` file in `backend-py/`:

```env
MONGO_URI="mongodb+srv://..."
OPENROUTER_API_KEY="your-openrouter-api-key"
OPENROUTER_MODEL="provider/model-name"
OPENROUTER_EMBEDDING_MODEL="openai/text-embedding-3-small"
ACCESS_TOKEN_SECRET_KEY="your-secret"
REFRESH_TOKEN_SECRET_KEY="your-refresh-secret"
ACCESS_TOKEN_DURATION="60"
REFRESH_TOKEN_DURATION="7"
POSTGRES_PASSWORD="your-postgres-admin-password"
POSTGRES_APP_ROLE_SECRET="a-different-long-random-secret-for-per-user-db-roles"
PROCEDURE_ADMIN_TOKEN="a-long-random-token-for-routine-approval"
POSTGRES_HOST="localhost"
POSTGRES_USER="postgres"
PORT=1008
```

---

## ☁️ Deployment

### Vercel backend

The [hosted frontend](https://qurate-jet.vercel.app) calls the [FastAPI deployment](https://qurate-api.vercel.app). Both Vercel projects track this repository. Use the [FastAPI preset](https://vercel.com/docs/frameworks/backend/fastapi) and root directory `backend-py` for the API. The entry point is `src/main.py` with the exported `app`. The local Docker entry point continues to use `server`.

Configure the API project with production secrets only. Keep real credentials out of the frontend and repository.

- Set `ENVIRONMENT=production`, `PUBLIC_APP_URL` and `CORS_ALLOWED_ORIGINS` to match the frontend deployment. Set separate access, refresh, procedure and PostgreSQL role secrets. Supply Atlas, OpenRouter and Resend credentials in server-side environment variables.
- Use `MONGO_DB_NAME=qurate-vercel` for hosted data. Local development uses `main-db`. Accounts, SQL databases and session state are separate. No migration runs on deploy.
- The Neon integration supplies `PGHOST_UNPOOLED`, `POSTGRES_USER` and `POSTGRES_PASSWORD`. Set `PGSSLMODE=require` and `PGCONNECT_TIMEOUT=10`. Use a direct PostgreSQL connection with database and role creation privileges for provisioning and advisory locks.
- For the free beta, set `SESSION_STORE=auto` and leave `REDIS_HOST` unset. The API uses shared expiring Atlas records when neither Redis URL is configured. Connecting a TLS Redis service via `REDIS_URL` or `KV_URL` takes precedence on the next deploy and invalidates earlier refresh sessions and pending confirmations. Redis is required for paid billing.
- Set `SNAPSHOTS_ENABLED=true`, `SNAPSHOT_BACKEND=gridfs` and a stable, backed-up `SNAPSHOT_ENCRYPTION_KEY` containing 32 random bytes encoded as URL-safe base64. Before a confirmed change or import, the Linux function runs PostgreSQL 18 pg_dump and stores a QSNAP1 encrypted archive in the `workspace_snapshots` GridFS bucket. The archive ID is the path in the PostgreSQL version ledger. Keep the key separate from the archive. Failure to preserve the previous state blocks the change. Monitor Atlas capacity and export backups independently.
- Keep `DODO_ENVIRONMENT=disabled` for personal testing on [Vercel Hobby](https://vercel.com/pricing). Review hosting eligibility and [billing checks](docs/billing.md) before a commercial launch. The default [function request limit](https://vercel.com/docs/functions/limitations) is 4.5 MB including upload form overhead.

### Alternative Render backend

The root `render.yaml` targets Render's free web-service and Key Value plans. Create a Blueprint from this repository in Render and enter the prompted secrets in Render's dashboard; never commit `backend-py/.env`. The PostgreSQL server is external because Qurate provisions a separate database and restricted role for each account. Configure `POSTGRES_HOST`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `POSTGRES_PORT` for a PostgreSQL administrator allowed to create roles and databases, and allow Render network access to that host. MongoDB and OpenRouter credentials are also entered during Blueprint setup.

**Free-tier limits:** Render free services sleep after 15 minutes without traffic, can take about a minute to wake, and have ephemeral filesystems. Free Key Value data can disappear on restart. Render does not offer free private services or persistent disks. For that reason this Blueprint sets `SNAPSHOTS_ENABLED=false`: database writes and imports fail closed until durable snapshot storage is configured. Do not turn this off while relying on the current local snapshot worker. The free service is appropriate for a demo/read-only preview, not production data. The generated access, refresh, procedure, and database-role secrets are shared through a Render environment group; keep the role secret stable after deployment.

Set `CORS_ALLOWED_ORIGINS` to the exact Vercel production origin (comma-separated if you use more than one), for example `https://qurate.example.com`. Do not include a trailing slash. The API no longer permits every HTTP origin.

### Vercel frontend CI/CD

Import `Aj242005/Qurate` into Vercel and set the project **Root Directory** to `frontend`. Set `VITE_BASE_URL=https://qurate-api.vercel.app` and rebuild after changes. Each push to the connected GitHub branch triggers Vercel's deployment checks.

Only the exact frontend origins listed in the backend's `CORS_ALLOWED_ORIGINS` can use the API from a browser. Add trusted preview origins individually if needed.

## 🤝 Contributing

Contributions are welcome! Please follow these steps:

1. **Fork** the repository
2. **Create** a feature branch: `git checkout -b feature/amazing-feature`
3. **Commit** your changes: `git commit -m 'Add amazing feature'`
4. **Push** to the branch: `git push origin feature/amazing-feature`
5. **Open** a Pull Request

---

## 📄 License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.

---

<div align="center">

**Built with 💜 by Akshit Jain**

<sub>Powered by OpenRouter · React · FastAPI · PostgreSQL · MongoDB</sub>

</div>
