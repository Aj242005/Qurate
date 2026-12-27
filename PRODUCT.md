# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Data analysts and teams are the primary users. They import spreadsheets or work with Qurate-managed tables, ask questions in everyday language, and use separate team workspaces with invited colleagues.

## Product Purpose

Qurate turns natural-language and voice requests into validated database actions and answers. A useful session starts with a data source, reaches an answer quickly, and makes any data-changing action clear before it runs.

## Operating Context

The product has a React/Vite frontend and a FastAPI backend. MongoDB stores accounts and chat context; PostgreSQL stores each account's tables and audit history; Redis stores refresh-token and temporary operation state. OpenRouter plans requests. Results can be text, tables, or graphs; summaries are user-triggered.

## Capabilities and Constraints

- Import CSV/Excel data; ask questions; inspect tables and graphs; request summaries.
- Supported writes are validated, shown for confirmation, and require a durable pre-change snapshot before commit.
- Data results stay out of the SQL-planning prompt.
- The dashboard must stay task-focused while the public landing page can use immersive 3D presentation.
- Team workspaces have isolated databases. Owners and admins can invite colleagues by email address as admins or members; the recipient must accept while signed in with that address. Automatic email delivery requires SMTP configuration; otherwise the UI supplies a copyable link.
- Owners can remove admins or members; admins can remove members. Removed members immediately lose access to team data.
- Owners assign table and column access to admins and members. Admins can assign members only a subset of their own access. Non-owners use generated PostgreSQL views and separate database logins; they cannot query the original tables. Row-level filtering is not implemented.
- The unmetered beta includes team workspaces. Free and Pro use one allowance per person across all workspaces, with no fee for adding colleagues. [Dodo billing](docs/billing.md) remains disabled until verified in test mode. SSO and self-service account deletion remain future work.

## Brand Commitments

Keep the Qurate name and the practical promise of querying data without writing SQL. Use clear, direct language and make data operations understandable.

## Evidence on Hand

The repository contains a working query UI, backend services, and screenshots of table and graph results under `docs/screenshots/`. It does not contain verified customers, testimonials, usage statistics, or a verified paid launch. Regional pricing is proposed.

## Product Principles

1. Make the first useful query obvious.
2. Show the source and shape of every answer.
3. Make irreversible operations deliberate and reviewable.
4. Keep the application usable without motion or 3D effects.

## Accessibility & Inclusion

Support keyboard navigation, reduced motion, readable contrast, voice input, and plain-language feedback for teammates with different levels of technical experience.
