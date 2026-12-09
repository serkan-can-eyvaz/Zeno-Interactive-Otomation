# Zeno Control Center

Central control plane for Zeno Interactive's distributed production nodes.

This repository contains **Task 01: Foundation Architecture & Local Development
Environment**. It provides the runnable skeleton of the system — frontend,
backend, database wiring and container infrastructure — with no agent,
authentication or orchestration features implemented yet.

---

## Project overview

Zeno Control Center is the shared web application through which the Zeno
Interactive team will manage computers ("Zeno Nodes"), AI agents, tasks and
pipelines. This task establishes only the foundation:

- A Next.js application shell that identifies the product and shows live
  backend/database status.
- A modular-monolith FastAPI backend with versioned routes, structured errors,
  environment-based configuration and database wiring.
- PostgreSQL managed through Docker Compose, with SQLAlchemy and Alembic.
- Docker images and health checks designed to run the same way on a Windows
  development PC and later on a Linux VDS.

### Explicit non-goals (deferred)

- Authentication and user roles (Task 02).
- Node Agent implementation.
- AI orchestration, task routing and pipelines.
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
│
├── backend/
│   ├── alembic/              # Migration environment + baseline revision
│   ├── alembic.ini
│   ├── app/
│   │   ├── api/v1/
│   │   │   ├── endpoints/health.py
│   │   │   └── router.py     # Aggregate v1 router
│   │   ├── core/             # config, logging, errors, middleware
│   │   ├── db/               # engine, sessions, declarative base
│   │   └── main.py           # FastAPI factory and lifespan
│   ├── tests/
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
| Styling        | Tailwind CSS 3                                 |
| Backend        | Python 3.12, FastAPI, Pydantic v2              |
| Configuration  | pydantic-settings (environment variables)      |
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

`ZENO_POSTGRES_PASSWORD` and the password inside `ZENO_DATABASE_URL` must match.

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

| Method | Path             | Description                                        |
| ------ | ---------------- | -------------------------------------------------- |
| GET    | `/`              | Service metadata                                   |
| GET    | `/health`        | Liveness — process is up                           |
| GET    | `/api/v1/health` | Readiness — process + PostgreSQL connectivity      |
| GET    | `/docs`          | Swagger UI                                         |
| GET    | `/openapi.json`  | OpenAPI schema                                     |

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
- Models: inherit from `app.db.base.Base`.
- Alembic reads the URL from application settings; no credentials live in
  `alembic.ini`.
- Revision `0001_baseline` is intentionally empty — domain tables arrive in
  later tasks.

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

```powershell
cd backend
pip install -r requirements-dev.txt
pytest
```

The included tests cover the liveness endpoint, request-ID propagation and the
structured 404 error envelope. The database readiness path is exercised by the
Compose health checks and the manual commands above.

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
  templates are tracked.
- Database credentials are supplied through environment variables.
- CORS is restricted to configured origins.
- Authentication, authorization and secret management are **out of scope for
  Task 01** and arrive in a later task.

---

## Roadmap

| Task   | Scope                                                        |
| ------ | ------------------------------------------------------------ |
| Task 01| Foundation: repo, frontend shell, API, database, Compose      |
| Task 02| Authentication, users and roles                               |
| Later  | Dynamic Zeno Nodes, Node Agents, task routing, AI orchestration, pipelines |

---

## License

This project is licensed under the Apache License 2.0. See [LICENSE](LICENSE).
