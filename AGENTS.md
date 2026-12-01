# Agent Instructions

The following documents contain the authoritative engineering rules for this
repository. Before inspecting the repository for a task, planning, editing, or
reviewing work, read and follow the guides that apply.

| Read | When the task involves |
|---|---|
| [Architecture](docs/architecture.md) | **Any module-code change**, module boundaries, Pydantic schema ownership, dependency injection, or composition wiring |
| [Database and migrations](docs/database_and_migrations.md) | ORM models, PostgreSQL schemas or constraints, sessions and transactions, Alembic, or seed data |
| [API contracts](docs/api_contracts.md) | Endpoints, HTTP contracts, router registration, or API ownership |
| [Authentication and authorization](docs/authentication_and_authorization.md) | Login or refresh, JWTs, route guards, permissions, or ownership, membership, and visibility checks |
| [Events and notifications](docs/events_and_notifications.md) | Event contracts, publishing and subscriptions, notification handlers, or delivery |
| [WebSockets](docs/websockets.md) | Socket authentication, connection management, heartbeats, messages, or cross-worker routing |
| [Pagination](docs/pagination.md) | Paginated lists, cursor or offset handling, keyset queries, or member-ID batching |
| [Shared infrastructure](docs/shared_infrastructure.md) | Environment configuration or shared exception handling |

For cross-cutting tasks, read every applicable document and skip unrelated ones.
Follow any nested `AGENTS.md` that adds guidance for its directory. Keep each
rule in its owning document and link to it from other files.
