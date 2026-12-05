# Database and migrations

## PostgreSQL schemas and models

- Each PostgreSQL schema has its own declarative base in
  `app/shared/database/base.py`, which defines the schema with `MetaData(schema=...)`
  and exports `ALL_METADATA` for Alembic.
- Models inherit the owning schema base. Do not repeat the schema name in
  `__table_args__` or schema-qualify in-schema foreign-key targets.
- Hard foreign keys are allowed only within the same PostgreSQL schema.
  Cross-schema references use UUIDs, optionally with owning-scope fields.
- `content.posts.community_id` is a required soft reference. Posts have no
  independent visibility column; see the [post access rules](authentication_and_authorization.md#domain-authorization).
- `admins.user_roles.user_id` is an in-schema foreign key to `admins.users.id`.
- Community visibility is stored lowercase. Inspect and explicitly normalize
  legacy uppercase rows with `scripts/inspect_pagination_data.py` outside Alembic
  migrations.

### Social graph constraints

- `social_graph.friend_requests` keeps directional `requester_id` and
  `receiver_id` fields. Enforce uniqueness for pending unordered pairs with a
  partial unique index on `LEAST(requester_id, receiver_id)` and
  `GREATEST(requester_id, receiver_id)`, filtered to `status='PENDING'`.
  PostgreSQL stores SQLAlchemy enum names (`PENDING`, `REJECTED`); API and
  service payloads use lowercase values.
- `social_graph.friendships` stores one row per unordered pair with
  `user_low=min(user_a, user_b)` and `user_high=max(user_a, user_b)`. Enforce
  `UNIQUE(user_low, user_high)`, `CHECK(user_low < user_high)`, and indexes on
  both columns.
- Accepting a friend request creates one canonical friendship row and deletes
  the request row.

## Database sessions

`app/shared/database/session.py` uses an async engine (`create_async_engine`).
`get_db()` yields an `AsyncSession` with this atomicity guard:

```python
async with AsyncSessionLocal() as session:
    try:
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()
```

## Alembic

- Alembic revisions define schema only.
- Alembic uses the synchronous `MIGRATION_DATABASE_URL` loaded from `.env`
  through `shared/config/settings.py`.
- `alembic/env.py` imports `app/modules/model_registry.py` and dynamically
  imports each listed model module to populate `ALL_METADATA` for autogenerate.
- Before online upgrades, `alembic/env.py` creates every known PostgreSQL
  schema and validates that metadata has no cross-schema foreign keys.
- All revisions live together in `alembic/versions/`; per-schema revision
  directories are forbidden.

## Default and reference data

- Create all bootstrap users, default roles and permissions, role matrices, and
  other default or reference rows explicitly in `scripts/seed/seed_<module_name>.py`.
  Use explicit scripts under `scripts/` for dummy or sample data. Migrations
  and runtime code must not insert any of this data. Request handling, service
  construction, app startup, and dependency wiring must never invoke seeding
  implicitly.
- Seed scripts own their `AsyncSessionLocal` lifecycle, commit or roll back
  explicitly, close the session in `finally`, and dispose the engine on exit.
- Document required initial data, such as system roles or permissions, beside
  the corresponding seed script.
- Community roles are global reference rows seeded only by
  `scripts/seed/seed_communities.py`. Community permissions are fixed, code-defined
  names represented by boolean columns on role rows rather than separate rows.
  Runtime code must not create or mutate the default catalog.
