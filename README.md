# Socialpunk API

Socialpunk is a backend API for a community-based social platform. A single
FastAPI application exposes a versioned API under `/api/v1`, with separate
JWT audiences for end users and system administrators.

## What it covers

| Domain | Responsibilities |
|---|---|
| Users | Account registration, sign-in, and profiles |
| Administration | System accounts, roles, and permissions |
| Social graph | Friend requests and friendships |
| Communities | Public and private communities, membership, and member roles |
| Content | Community posts, feeds, and moderation |
| Notifications | Notification inbox, read state, and a WebSocket endpoint |

## Architecture

The backend is a modular monolith built with Python, FastAPI, Pydantic, and
async SQLAlchemy. PostgreSQL stores each domain's data in a separate schema,
and Alembic manages schema changes.

- [`app/modules/`](app/modules/) contains the domain modules and their API routes.
- [`app/shared/`](app/shared/) contains application infrastructure and dependency wiring.
- [`alembic/`](alembic/) contains database migrations.
- [`scripts/`](scripts/) contains seed, maintenance, and manual benchmark commands.

## Run locally

Use Python 3.13, [uv](https://docs.astral.sh/uv/), and a local PostgreSQL
database. Copy [`.env.example`](.env.example) to `.env`, set the database URLs,
and replace `SECRET_KEY`. Point `DATABASE_URL` and `MIGRATION_DATABASE_URL`
at the same development database using the drivers shown in the example.

From the repository root:

```bash
uv sync --locked
uv run alembic upgrade head
uv run python -m scripts.seed.seed_communities
uv run python -m scripts.seed.seed_admins
uv run uvicorn app.main:app --reload
```

Open the [interactive API docs](http://127.0.0.1:8000/docs) to explore the
available endpoints.

## Tests

Run the regular suite from the repository root:

```bash
uv run --locked pytest
```

The suite needs no `.env` or preconfigured database. Start Docker for the
PostgreSQL integration tests; Testcontainers starts a disposable PostgreSQL
instance only when a test needs it. Run an individual suite by directory;
the unit and architecture commands do not need Docker:

```bash
uv run --locked pytest tests/unit
uv run --locked pytest tests/architecture
uv run --locked pytest tests/integration
```

## Manual benchmarks

Run the pagination benchmark separately against a development PostgreSQL
database configured through `DATABASE_URL`. It creates temporary schemas and
rolls back its synthetic data after the run.

```bash
uv run python -m scripts.benchmarks.benchmark_pagination --rows 100000
```

Add `--full-plans` to include PostgreSQL plans in the JSON report.

## Project documentation

- [Architecture](docs/architecture.md)
- [API contracts](docs/api_contracts.md)
- [Database and migrations](docs/database_and_migrations.md)
- [Engineering guide index](AGENTS.md)
