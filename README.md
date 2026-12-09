# Zeno Control Center

Central control plane for Zeno Interactive's distributed production nodes.

This repository contains **Task 01 (Foundation)**, **Task 02 (Database and
User System)** and **Task 03 / Stage 1 (Zeno Core architecture)**. It provides
the runnable skeleton — frontend, backend, database wiring and container
infrastructure — plus the user, authentication, session, RBAC, team and
audit-log foundation, and the module registry / integration contract design
for Zeno Core. Node agents, external integrations and AI orchestration are not
implemented yet.

---

## Project overview

Zeno Control Center is the shared web application through which the Zeno
Interactive team will manage computers ("Zeno Nodes"), AI agents, tasks and
pipelines. The current state includes:

- A Next.js application shell that identifies the product and shows live
  backend/database status.
- A modular-monolith FastAPI backend with versioned routes, structured errors,
  environment-based configuration and database wiring.
- Server-side authentication with Argon2id password hashes, opaque hashed
  session tokens, HttpOnly cookies and CSRF protection.
- Central RBAC (owner/admin/member/viewer), user management, the Team Manager
  data foundation and an append-only audit log.
- Zeno Core module contracts: versioned manifests, explicit permission grants,
  an adapter protocol, health states and extensible connection types. Stage 1
  defines the boundaries; external tools are not integrated yet.
- PostgreSQL managed through Docker Compose, with SQLAlchemy and Alembic.
- Docker images and health checks designed to run the same way on a Windows
  development PC and later on a Linux VDS.

### Explicit non-goals (deferred)

- Frontend login or dashboard UI (the API is ready; UI comes later).
- Node Agent implementation and real node registration.
- AI orchestration, task routing and pipelines.
- Email invitations / external notification delivery, MFA.
- Any hardcoded PC01–PC04 nodes. Nodes will be **dynamically registered** in a
  later task; nothing in this foundation assumes a fixed number of computers.

---

## Architecture

```
┌──────────────────────────────┐
│  Browser                     │
│  http://localhost:3000       │
└──────────────┬───────────────┘
               │  HTTP (JSON)
┌──────────────▼───────────────┐        ┌───────────────────────────┐
│  frontend (Next.js)          │        │  backend (FastAPI)        │
│  App Router · React · TS     │        │  /health                  │
│  Tailwind CSS                │        │  /api/v1/health           │
└──────────────────────────────┘        │  /docs (OpenAPI)          │
                                        └─────────────┬─────────────┘
                                                      │ SQLAlchemy (async)
                                        ┌─────────────▼─────────────┐
                                        │  db (PostgreSQL 16)       │
                                        │  persistent volume        │
                                        └───────────────────────────┘
```

All three services run in the same Docker Compose project during development.
The design is a **modular monolith**: one backend deployment with clearly
separated modules (`api`, `core`, `db`), not microservices. Kubernetes is
intentionally not used.

The frontend talks to the backend directly over HTTP. The backend URL is
configurable through `NEXT_PUBLIC_API_URL`, so the same images work on
`localhost` and on a Linux VDS with a different public hostname.

Inside the backend, HTTP concerns (`app/api`), business logic (`app/services`),
security primitives (`app/core`), persistence (`app/models`, `app/db`) and
request/response contracts (`app/schemas`) are separated. The RBAC permission
matrix lives in `app/core/permissions.py`; endpoints request a permission from
the central authorization dependency rather than checking role names inline.

### Zeno Core module boundaries (Task 03 / Stage 1)

Zeno Core is the brain: it owns identity, RBAC, approvals, policy, central
data, audit and the module registry. External tools are replaceable
integrations, never the source of truth.

- Contracts live in `backend/app/core/modules/`:
  `ModuleManifest`, `ModuleAdapter`, connection/health enums and an in-memory
  reference `ModuleRegistry`.
- Modules declare required scopes (`namespace:action`); registration fails
  unless an operator grant is a superset. Grants are immutable for the
  registration lifetime and modules cannot grant themselves anything.
- Connection types are defined for REST, MCP, webhook, node/worker and
  external services. **None are implemented in Stage 1.**
- Disabling or losing a module never stops the core; module actions are
  denied while disabled.
- Full architecture, data-ownership and VDS/Node topology:
  [`Docs/architecture/zeno-core-stage1.md`](Docs/architecture/zeno-core-stage1.md).

---

## Repository structure

```
Zeno-Interactive-Otomation/
├── .env.example              # Environment template (placeholders only)
├── .gitignore
├── LICENSE                   # Apache License 2.0 (preserved)
├── README.md
├── docker-compose.yml        # db + backend + frontend, with health checks
├── Docs/                     # Project vision / technical reference
│   └── architecture/         # Zeno Core Stage 1 architecture
│
├── backend/
│   ├── alembic/              # Migrations (baseline + user system)
│   ├── alembic.ini
│   ├── app/
│   │   ├── api/v1/
│   │   │   ├── deps.py       # auth, RBAC and CSRF dependencies
│   │   │   ├── endpoints/    # health, auth, users, teams, audit
│   │   │   └── router.py     # Aggregate v1 router
│   │   ├── cli/bootstrap.py  # one-time first-owner creation
│   │   ├── core/             # config, security, permissions, errors
│   │   │   └── modules/      # manifest, adapter contract, registry
│   │   ├── db/               # engine, sessions, base, role seed
│   │   ├── models/           # User, Role, Team, Session, AuditLog
│   │   ├── schemas/          # Pydantic request/response contracts
│   │   ├── services/         # auth, user, team, audit, bootstrap logic
│   │   └── main.py           # FastAPI factory and lifespan
│   ├── tests/                # unit + API + DB integration tests
│   ├── Dockerfile
│   ├── requirements.txt
│   └── requirements-dev.txt
│
└── frontend/
    ├── app/                  # Next.js App Router (layout, page, styles)
    ├── components/           # Reusable UI components
    ├── lib/api/              # Typed API client
    ├── public/
    ├── Dockerfile
    ├── package.json
    ├── tailwind.config.ts
    └── tsconfig.json
```

---

## Technology stack

| Layer          | Technology                                     |
| -------------- | ---------------------------------------------- |
| Frontend       | Next.js 16 (App Router), React 19, TypeScript  |
| Styling        | Tailwind CSS 3 (no auth UI yet)                 |
| Backend        | Python 3.12, FastAPI, Pydantic v2              |
| Configuration  | pydantic-settings (environment variables)      |
| Password hashing | Argon2id (`argon2-cffi`)                     |
| Sessions       | Opaque random tokens, SHA-256 hashed at rest   |
| Database       | PostgreSQL 16                                  |
| ORM / migrate  | SQLAlchemy 2 (async, asyncpg), Alembic         |
| Infrastructure | Docker Compose                                 |

No UI kit or extra runtime libraries were added. `shadcn/ui` is not used yet
because the foundation shell does not need it; it can be introduced later
without architectural changes.

---

## Prerequisites

| Tool           | Version                          |
| -------------- | -------------------------------- |
| Docker Desktop | 4.x (Compose v2)                 |
| Node.js        | 20.9+ (22 LTS recommended)       |
| Python         | 3.12+ (only for non-Docker dev)  |
| Git            | 2.x                              |

Docker Compose is the primary way to run the full stack and is the only
prerequisite required for the acceptance checks.

---

## Windows installation

1. **Install Git** — <https://git-scm.com/download/win>
2. **Install Docker Desktop** — <https://www.docker.com/products/docker-desktop/>
   - During installation, keep the **WSL 2** backend enabled.
   - After installation, start Docker Desktop and wait until it reports
     "Engine running".
3. **Install Node.js 22 LTS** (optional, for local frontend development) —
   <https://nodejs.org/>
4. **Install Python 3.12** (optional, for local backend development) —
   <https://www.python.org/downloads/windows/>
   - Tick **"Add python.exe to PATH"** in the installer.
   - Verify with `python --version`. If Windows opens the Microsoft Store
     instead, disable the App Execution Alias for `python`/`python3` in
     **Settings → Apps → Advanced app settings → App execution aliases**.
5. Verify the toolchain:

   ```powershell
   git --version
   docker --version
   docker compose version
   node --version
   python --version
   ```

---

## Environment configuration

Copy the template and adjust the values:

```powershell
Copy-Item .env.example .env
```

> `.env` is git-ignored. Never commit real credentials.
> `.env.example` contains placeholders only and is safe to commit.

| Variable              | Purpose                                              | Default                              |
| --------------------- | ---------------------------------------------------- | ------------------------------------ |
| `APP_NAME`            | Service name shown by the API                        | `Zeno Control Center`                |
| `APP_ENV`             | Environment label                                    | `development`                        |
| `DEBUG`               | Enables debug behaviour / SQL echo                    | `false`                              |
| `LOG_LEVEL`           | Python log level                                     | `INFO`                               |
| `API_V1_PREFIX`       | Versioned API prefix                                 | `/api/v1`                            |
| `CORS_ORIGINS`        | Comma-separated browser origins allowed by the API   | `http://localhost:3000`              |
| `ZENO_POSTGRES_USER`       | Database user                                   | `zeno`                               |
| `ZENO_POSTGRES_PASSWORD`   | Database password                               | placeholder — **change it**          |
| `ZENO_POSTGRES_DB`         | Database name                                   | `zeno_control_center`                |
| `ZENO_DATABASE_URL`        | SQLAlchemy async URL used by the backend        | `postgresql+asyncpg://…@db:5432/…`   |
| `NEXT_PUBLIC_API_URL` | Backend URL as seen by the browser                   | `http://localhost:8000`              |
| `BACKEND_PORT`        | Host port for the backend                            | `8000`                               |
| `FRONTEND_PORT`       | Host port for the frontend                           | `3000`                               |
| `ZENO_POSTGRES_PORT`  | Loopback host port for PostgreSQL                    | `5433`                               |
| `SESSION_TTL_HOURS`   | Server-side session lifetime in hours                | `12`                                 |
| `SESSION_COOKIE_SECURE` | Send cookies only over HTTPS (enable in production) | `false`                              |
| `AUTH_MAX_LOGIN_ATTEMPTS` | Failed logins allowed per window                  | `5`                                  |
| `AUTH_RATE_LIMIT_WINDOW_SECONDS` | Login rate-limit window                   | `900`                                |
| `BOOTSTRAP_OWNER_USERNAME` | Optional CLI input for first-owner creation     | unset                                |
| `BOOTSTRAP_OWNER_EMAIL`    | Optional CLI input for first-owner creation     | unset                                |
| `BOOTSTRAP_OWNER_PASSWORD` | Optional CLI input; prefer the interactive prompt | unset                              |

`ZENO_POSTGRES_PASSWORD` and the password inside `ZENO_DATABASE_URL` must match.
Bootstrap variables are only read by the one-time CLI command; never commit
real values.

> Database variables are `ZENO_`-prefixed deliberately. Docker Compose lets
> host-machine environment variables override `.env`, so generic names like
> `POSTGRES_USER` can leak in from other projects. The prefix keeps this
> project isolated.

---

## Startup instructions

### Option A — Full stack with Docker Compose (recommended)

```powershell
# from the repository root
Copy-Item .env.example .env   # first time only
docker compose up --build
```

The backend container runs `alembic upgrade head` before starting Uvicorn, so
the schema is migrated automatically.

| Service  | URL                              |
| -------- | -------------------------------- |
| Frontend | <http://localhost:3000>          |
| Backend  | <http://localhost:8000>          |
| API docs | <http://localhost:8000/docs>     |
| Postgres | `127.0.0.1:5433` (loopback only) |

> PostgreSQL is bound to `127.0.0.1:<ZENO_POSTGRES_PORT>` and defaults to host
> port **5433** (inside the container it remains 5432). The loopback binding
> means it is reachable from the development PC but **not** exposed on a VDS
> public interface. 5433 avoids conflicts with a PostgreSQL instance already
> installed on Windows. The backend reaches the database over the internal
> Compose network at `db:5432`; no host publishing is needed for the
> application to work.

### Create the first Owner (required once)

There is no public signup. On a fresh database the user table is empty, so
authentication cannot be used until the one-time bootstrap runs:

```powershell
docker compose exec backend python -m app.cli.bootstrap `
  --username owner `
  --email owner@example.com `
  --first-name "Owner" `
  --last-name "Account"
```

The password is prompted securely (or read from `BOOTSTRAP_OWNER_PASSWORD`).
The command:

- creates the **first and only** bootstrap owner,
- refuses to run once **any** user exists, so it cannot overwrite an existing
  installation,
- stores an Argon2id hash and writes a `bootstrap_owner_created` audit entry.

Run it a second time and it exits with code 2. Later owners are created by an
existing owner through `POST /api/v1/users` with `"role": "owner"`.

Stop the stack:

```powershell
docker compose down          # keeps the database volume
docker compose down -v       # also deletes the database volume
```

### Option B — Local development (hot reload)

**Database** (only PostgreSQL in Docker):

```powershell
docker compose up -d db
```

**Backend**:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
Copy-Item backend\.env.example backend\.env   # optional local override
cd backend
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

When the backend runs on the host, PostgreSQL is reachable at `localhost`
(host port `5433` by default), not at the Compose service name `db`. Set this
in `backend/.env` (it takes precedence over the root `.env` only for local
runs):

```dotenv
DATABASE_URL=postgresql+asyncpg://zeno:change-me-strong-password@localhost:5433/zeno_control_center
```

Alternatively use the root `.env` as-is and run only the backend inside Docker.

**Frontend**:

```powershell
cd frontend
npm install
Copy-Item .env.example .env.local   # first time only
npm run dev
```

The app opens at <http://localhost:3000>. The browser calls
`NEXT_PUBLIC_API_URL` directly, so the backend must allow the frontend origin
in `CORS_ORIGINS`.

---

## API

| Method | Path                                        | Auth / permission            |
| ------ | ------------------------------------------- | ---------------------------- |
| GET    | `/`                                         | public                       |
| GET    | `/health`                                   | public — liveness            |
| GET    | `/api/v1/health`                            | public — readiness + DB      |
| POST   | `/api/v1/auth/login`                        | public                       |
| POST   | `/api/v1/auth/logout`                       | session + CSRF               |
| GET    | `/api/v1/auth/me`                           | session                      |
| POST   | `/api/v1/auth/change-password`              | session + CSRF               |
| GET    | `/api/v1/auth/sessions`                     | session (own sessions)       |
| DELETE | `/api/v1/auth/sessions/{session_id}`        | session + CSRF (own only)    |
| GET    | `/api/v1/users`                             | `users:view`                 |
| POST   | `/api/v1/users`                             | `users:create` + CSRF        |
| GET    | `/api/v1/users/{user_id}`                   | `users:view` (self allowed)  |
| PATCH  | `/api/v1/users/{user_id}`                   | `users:update` / self fields |
| POST   | `/api/v1/users/{user_id}/deactivate`        | `users:deactivate` + CSRF    |
| POST   | `/api/v1/users/{user_id}/activate`          | `users:deactivate` + CSRF    |
| POST   | `/api/v1/users/{user_id}/revoke-sessions`   | `users:revoke_sessions`      |
| GET    | `/api/v1/teams`                             | `teams:view`                 |
| POST   | `/api/v1/teams`                             | `teams:manage` + CSRF        |
| GET    | `/api/v1/teams/{team_id}/members`           | `team_members:view`          |
| POST   | `/api/v1/teams/{team_id}/members`           | `team_members:manage` + CSRF |
| PATCH  | `/api/v1/teams/{team_id}/members/{id}`      | `team_members:manage` + CSRF |
| POST   | `/api/v1/teams/{team_id}/members/{id}/deactivate` | `team_members:manage` + CSRF |
| GET    | `/api/v1/audit-logs`                        | `audit:view`                 |
| GET    | `/docs`, `/openapi.json`                    | public — OpenAPI             |

> `POST`, `PATCH` and `DELETE` requests made with a session cookie must also
> send `X-CSRF-Token` equal to the `zeno_csrf` cookie (double-submit CSRF).

All errors use one envelope:

```json
{
  "error": {
    "code": "not_found",
    "message": "Not Found",
    "details": null,
    "request_id": "b0f0c1e2-…"
  }
}
```

Every response carries an `X-Request-ID` header (client-supplied values are
preserved), which is also echoed in error payloads.

### Example: log in and call a protected endpoint

```powershell
# Session + CSRF cookies are set by the login response.
curl.exe -c cookies.txt -X POST http://localhost:8000/api/v1/auth/login `
  -H "Content-Type: application/json" `
  -d '{\"identifier\":\"owner\",\"password\":\"<your-password>\"}'

# The response body contains `csrf_token`; send it on state-changing requests.
curl.exe -b cookies.txt http://localhost:8000/api/v1/auth/me
curl.exe -b cookies.txt -X POST http://localhost:8000/api/v1/teams `
  -H "Content-Type: application/json" -H "X-CSRF-Token: <csrf_token>" `
  -d '{\"name\":\"Art Team\"}'
```

---

## User system

### Data model

| Table              | Purpose                                                        |
| ------------------ | -------------------------------------------------------------- |
| `roles`            | Seeded system roles: owner, admin, member, viewer               |
| `users`            | Account, Argon2id hash, role FK, active flag, last login, timestamps |
| `user_sessions`    | Hashed opaque session token, expiry, revocation, IP/user agent  |
| `teams`            | Collaboration groups (Team Manager foundation)                 |
| `team_memberships` | User↔team link, team role (`lead`/`member`/`viewer`), active/inactive |
| `audit_logs`       | Append-only security events                                    |

- Emails and usernames are normalised to lowercase and protected by unique
  constraints. UUIDs are used for user, team, session and audit identifiers.
- Domain timestamps are timezone-aware UTC.
- Users are deactivated rather than deleted, preserving FK integrity. Sessions
  revoke on deactivation; memberships can be set inactive without deleting
  history.
- Foreign keys are ready for later relations to nodes, agents, tasks and
  pipelines.

### Authentication and sessions

- Passwords are hashed with **Argon2id**; the hash is never returned by the API
  and rehashed on login when parameters change.
- Password policy: at least 12 characters with lower, upper, digit and symbol.
- Login accepts a username or email. Unknown user, wrong password and inactive
  account all return the same `401 invalid_credentials` message.
- Failed logins are rate limited per username+IP (default 5 failures / 15
  minutes → `429 rate_limited`).
- Sessions are **server-side**: a random 48-byte opaque token is sent to the
  client; only its SHA-256 hash is stored. Sessions are centrally revocable.
- `zeno_session` cookie is `HttpOnly`, `SameSite=Lax`, path `/`, with a
  configurable TTL. Set `SESSION_COOKIE_SECURE=true` behind HTTPS.
- `zeno_csrf` is a readable companion cookie; state-changing requests must echo
  it in `X-CSRF-Token` (double-submit CSRF).
- Logout revokes the session. Password change revokes **all** sessions.
  Deactivation and role changes also revoke the affected user's sessions.
- Session listing exposes only metadata (id, timestamps, IP/user-agent,
  current flag) — never tokens.

### Roles and permissions

Permissions are defined once in `app/core/permissions.py`; endpoints depend on
`require_permission(...)`. The initial matrix:

| Action                       | Owner | Admin | Member | Viewer |
| ---------------------------- | :---: | :---: | :----: | :----: |
| View users                   |  ✓    |  ✓    |   ✓    |   ✗    |
| Create users                 |  ✓    |  ✓    |   ✗    |   ✗    |
| Update users / change role   |  ✓    |  ✓*   |   ✗    |   ✗    |
| Deactivate / activate users  |  ✓    |  ✓*   |   ✗    |   ✗    |
| Revoke another user's sessions | ✓   |  ✓*   |   ✗    |   ✗    |
| View own profile             |  ✓    |  ✓    |   ✓    |   ✓    |
| Change own password          |  ✓    |  ✓    |   ✓    |   ✓    |
| View teams / members         |  ✓    |  ✓    |   ✓    |   ✓    |
| Create teams / manage members|  ✓    |  ✓    |   ✗    |   ✗    |
| View audit log               |  ✓    |  ✓    |   ✗    |   ✗    |

`*` Admins cannot modify owner accounts, grant the owner role, or activate /
deactivate a passive owner. These rules are enforced in the service layer.
Additional safeguards:

- The last active owner cannot be deactivated or demoted. Owner-governance
  mutations (owner creation, role changes, deactivations, bootstrap) take a
  PostgreSQL transaction-scoped advisory lock (`pg_advisory_xact_lock`) before
  reading the owner count, so concurrent requests cannot remove the last
  active owner. The count check and the mutation commit atomically.
- Users cannot change their own role or deactivate themselves.
- Member/profile updates only expose self-service fields; no UI/API trust is
  placed in the frontend.
- Team roles are collaborative metadata; system authorization always uses the
  user's system role.

### Team Manager foundation

Teams and memberships are stored with their own role and status. Membership
creation, update and deactivation are audited. Inactive memberships are
excluded from the default member list (`?include_inactive=true` shows history).
No email invitation service is implemented; the schema is ready for that later.

### Audit log

`app/services/audit_service.py` is the only writer. Entries contain event type,
actor (nullable for failed logins/bootstrap), resource, result, request ID,
IP address and optional non-sensitive detail. Recorded events include:

`login_success`, `login_failure`, `logout`, `user_created`, `user_updated`,
`user_deactivated`, `user_activated`, `role_changed`,
`team_membership_changed`, `team_created`, `password_changed`,
`session_revoked`, `bootstrap_owner_created`.

Passwords and raw session tokens are never written. Audit rows are exposed
through a read-only endpoint and the database migration installs a trigger that
rejects `UPDATE`/`DELETE` on `audit_logs`.

---

## Health checks

```powershell
curl.exe http://localhost:8000/health
curl.exe http://localhost:8000/api/v1/health
```

Liveness:

```json
{
  "status": "ok",
  "service": "Zeno Control Center",
  "version": "0.1.0",
  "environment": "development"
}
```

Readiness (database reachable):

```json
{
  "status": "ok",
  "service": "Zeno Control Center",
  "version": "0.1.0",
  "environment": "development",
  "timestamp": "2026-12-09T12:00:00Z",
  "checks": {
    "database": { "status": "ok", "latency_ms": 1.42, "error": null }
  }
}
```

If PostgreSQL is unavailable, `/api/v1/health` returns **HTTP 503** with
`"status": "degraded"` and `checks.database.status = "error"`.

### Compose health checks (actual behaviour)

| Service  | Healthcheck command                              | Verifies                                      |
| -------- | ------------------------------------------------ | --------------------------------------------- |
| `db`     | `pg_isready -U $POSTGRES_USER -d $POSTGRES_DB`   | PostgreSQL accepts connections                |
| `backend`| `GET /health` via Python `urllib`                | Uvicorn process responds (liveness)           |
| `frontend`| `wget --spider /`                               | Next.js serves the application                |

The backend starts only after `db` reports healthy
(`depends_on: condition: service_healthy`). Its container healthcheck uses the
**liveness** endpoint deliberately, so a temporary database outage does not
restart the API; database connectivity is exposed separately by the readiness
endpoint `/api/v1/health` (HTTP 503 when unavailable).

```powershell
docker compose ps
```

All three services should report `healthy`.

---

## Database and migrations

- Engine: SQLAlchemy 2 async (`asyncpg`).
- Models: inherit from `app.db.base.Base` and are registered via
  `app/models/__init__.py`.
- Alembic reads the URL from application settings; no credentials live in
  `alembic.ini`.
- Revision `0001_baseline` is empty; `0002_user_system` creates the role,
  user, session, team, membership and audit tables, seeds the four roles and
  installs the append-only audit trigger.
- Fresh `alembic upgrade head` and `downgrade base` → `upgrade head` have both
  been verified on a clean database.

```powershell
cd backend
alembic upgrade head                 # apply migrations
alembic revision --autogenerate -m "add nodes"   # create a new revision
alembic downgrade -1                 # roll back one revision
```

To verify connectivity manually:

```powershell
docker compose exec db pg_isready -U zeno -d zeno_control_center
docker compose exec backend python -c "import asyncio; from app.db.session import check_database; print(asyncio.run(check_database()))"
```

---

## Tests

The suite requires PostgreSQL. The simplest way to run it is inside the Compose
network, where the test database is created automatically:

```powershell
docker compose up -d db
docker compose run --rm --no-deps `
  -v "${PWD}/backend:/app" -w /app `
  -e DATABASE_URL=postgresql+asyncpg://zeno:change-me-strong-password@db:5432/zeno_control_center `
  -e APP_ENV=test `
  backend sh -c "pip install -q -r requirements-dev.txt && python -m pytest -q"
```

Or locally after activating a virtualenv (the backend must be able to reach the
database):

```powershell
cd backend
pip install -r requirements-dev.txt
pytest
```

`tests/conftest.py` derives a dedicated `<database>_test` database, creates it
if needed, builds the schema from the ORM metadata and truncates data between
tests. It never touches the development database. Tests cover:

- user creation, unique email/username, Argon2id hashing, inactive login,
- login success/failure with identical errors, rate limiting, logout, expired
  sessions, session listing/revocation, password change and old-password
  invalidation,
- cookie flags, CSRF rejection and acceptance,
- RBAC for anonymous, viewer, member, admin and owner, self-escalation,
  last-owner safeguard, admin/owner boundaries (including that only an owner
  may activate a passive owner account),
- session revocation on deactivation and role change,
- team membership create/update/deactivate and audit entries,
- audit event coverage and absence of secrets,
- one-time bootstrap creation, second-run refusal and rollback cleanliness,
- concurrent bootstrap attempts (only one succeeds, no partial records) and
  concurrent owner demotion/deactivation (at least one active owner remains)
  with deterministic overlap synchronization around the real advisory lock;
  these run against real PostgreSQL,
- module contract/registry semantics: self-grant rejection, grant subset,
  version compatibility, connection types, disable isolation and health state,
- existing health, error-envelope and request-ID tests.

Current result: **67 passed**.

---

## Troubleshooting

**`error during connect: … dockerDesktopLinuxEngine: The system cannot find the
file specified`**
Docker Desktop is not running. Start it and wait for "Engine running". On
Windows, WSL 2 must be installed (`wsl --install`) and virtualization enabled
in BIOS.

**Port already in use (`3000`, `8000` or `5433`)**
Change `FRONTEND_PORT`, `BACKEND_PORT` or `ZENO_POSTGRES_PORT` in `.env`, or stop
the process using the port:

```powershell
netstat -ano | findstr :8000
```

**Frontend shows "Unreachable" / CORS error in the browser console**
- Confirm the backend is up: `curl.exe http://localhost:8000/health`.
- Confirm `NEXT_PUBLIC_API_URL` points to the backend from the browser's point
  of view.
- Confirm the frontend origin is listed in `CORS_ORIGINS` (comma-separated).
  Rebuild the frontend after changing `NEXT_PUBLIC_API_URL` — it is embedded at
  build time.

**`/api/v1/health` returns 503 / database error**
- `docker compose ps` — is `db` healthy?
- `docker compose logs db` — check for startup errors.
- Verify the password in `ZENO_DATABASE_URL` matches
  `ZENO_POSTGRES_PASSWORD`.
- From inside Compose, the host must be `db`, not `localhost`.

**Login returns `401 invalid_credentials`**
- Verify the account exists, is active (`is_active=true`) and the password is
  correct. The message is intentionally identical for every failure case.
- If you have not created an owner yet, run the bootstrap command above.

**`403 csrf_failed` on POST/PATCH/DELETE**
Send the `X-CSRF-Token` header with the value of the `zeno_csrf` cookie (or the
`csrf_token` from the login response). A stale cookie after logout also causes
this; log in again.

**`429 rate_limited` during login**
Wait for the retry window (`AUTH_RATE_LIMIT_WINDOW_SECONDS`, default 900 s) or
restart the backend process (the limiter is in-memory).

**Bootstrap says "the database already contains users"**
This is expected: the one-time command is permanently disabled after the first
account exists. Use an owner account to create further users via the API. To
start over in development, `docker compose down -v` and bring the stack back up.

**Tests cannot connect / use the wrong database**
Run them with `APP_ENV=test` and a `DATABASE_URL` the container can reach.
`ZENO_TEST_DATABASE_URL` can override the derived `<database>_test` name.

**`alembic` cannot connect**
Run Alembic from `backend/` and ensure `DATABASE_URL` is set (root `.env` or
`backend/.env`) with the correct host for where the command runs.

**`python` opens the Microsoft Store on Windows**
Disable the App Execution Alias for `python` (see Windows installation), or use
Docker for the backend.

**Docker build is slow or fails on network**
The frontend build runs `npm ci` from `package-lock.json`; the backend installs
pinned wheels. Check connectivity/proxy settings and retry.

**Reset everything**

```powershell
docker compose down -v
docker compose up --build
```

---

## Security notes

- No secrets are committed. `.env` files are ignored; only `.env.example`
  templates are tracked. The bootstrap flow never introduces default
  credentials.
- Passwords: Argon2id, strong policy, no plaintext storage, rehash on login.
- Sessions: 288-bit opaque tokens, only SHA-256 hashes stored, HttpOnly,
  SameSite=Lax cookies, configurable expiry, server-side revocation.
- CSRF: double-submit cookie + `X-CSRF-Token` on unsafe methods.
- RBAC is enforced in the backend by a central permission dependency; hiding
  UI is never the control.
- Brute-force protection: per username+IP login rate limiting. The limiter is
  in-memory, so a multi-process/multi-instance deployment should move it to a
  shared store.
- Audit log is append-only (no mutation endpoints and a DB trigger blocking
  UPDATE/DELETE). It never stores passwords or raw tokens.
- Cross-row invariants (last active owner, single bootstrap) use PostgreSQL
  transaction advisory locks, so they hold under concurrent requests.
- External modules are integration adapters, not the core: they cannot access
  the core database, self-grant scopes, bypass RBAC/approval rules, or stop
  the core when they are disabled or unreachable.
- Production: set `SESSION_COOKIE_SECURE=true`, serve over HTTPS, replace the
  example database password, and terminate TLS at a trusted proxy. The app
  currently uses the direct client IP; forwarding-header trust must be added
  deliberately before relying on proxy-provided IPs.
- Email delivery, MFA and password reset are not implemented yet; the schema
  does not conflict with adding them later.

---

## Roadmap

| Task   | Scope                                                        |
| ------ | ------------------------------------------------------------ |
| Task 01| Foundation: repo, frontend shell, API, database, Compose      |
| Task 02| ✅ Database and user system: auth, sessions, RBAC, teams, audit |
| Task 03 / Stage 1 | ✅ Zeno Core boundaries, module registry contract, integration contract, data ownership |
| Later  | Persistent module registry/API, Node Agents, approvals enforcement, external integrations, task routing, AI orchestration, pipelines |

---

## License

This project is licensed under the Apache License 2.0. See [LICENSE](LICENSE).
