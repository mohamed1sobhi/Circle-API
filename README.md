# Socialpunk API

FastAPI / SQLAlchemy / PostgreSQL social-media API. See the [engineering rules
index](AGENTS.md) for topic-specific guidance.

## Pagination

See the [pagination contract](docs/pagination.md) for the endpoint reference,
response examples, and internal batching. Clients migrating from offset-based
scrolling can follow the [cursor request example](docs/pagination.md#cursor-endpoints).

## Database rollout

Revision `d7e9a102bc34` corrects pending-pair uniqueness and adds these indexes:

| Table | New index coverage |
|---|---|
| `content.posts` | Live-post community, author, and global chronological keysets |
| `notifications.notifications` | Recipient chronological keyset; unread recipient lookup |
| `communities.communities` | Public chronological discovery |
| `communities.community_members` | Community/join-time/member-ID keyset, including user ID |
| `social_graph.friend_requests` | Pending receiver chronological keyset |
| `social_graph.friendships` | Reverse canonical-pair traversal `(user_high, user_low)` |

See the [social graph constraints](docs/database_and_migrations.md#social-graph-constraints)
for the corrected pending-pair predicate and status conventions. Pair lookup
uses the same expressions as the unique index. Existing single-column indexes
are retained.

Run from the repository root using the configured environment:

```bash
.venv/bin/python -m scripts.inspect_pagination_data
```

This reports raw visibility/status counts and duplicate pending-pair counts.
If legacy `PUBLIC` / `PRIVATE` visibility rows exist, explicitly normalize them:

```bash
.venv/bin/python -m scripts.inspect_pagination_data --normalize-visibility
```

The repair changes only those uppercase visibility values and commits
transactionally; it inserts or deletes no rows. If duplicate pending pairs are
reported, resolve which requests to retain before upgrading. No request is
automatically deleted. Unexpected visibility values must also be resolved.

Then apply the schema migration before deploying the updated API:

```bash
.venv/bin/alembic upgrade head
```

The migration checks legacy visibility and duplicate pairs before changing
indexes, and fails with an actionable message rather than silently rewriting
data. Index builds are transactional, not concurrent; schedule the upgrade
appropriately for a busy populated database. Downgrade removes the new indexes
and restores the previous pending-pair predicate, so it also restores that
older revision's uniqueness defect. The visibility repair is not undone.

## Verification

Unit and HTTP-contract tests:

```bash
.venv/bin/python -m pytest -q
```

PostgreSQL integration tests are enabled by `TEST_DATABASE_URL`:

```bash
TEST_DATABASE_URL="postgresql+asyncpg://USER:PASSWORD@HOST/DATABASE" \
  .venv/bin/python -m pytest -q
```

The integration fixtures create uniquely named, transaction-local schemas and
roll back all tables/data at teardown. They require schema-creation privileges
but never read or modify application tables. The migration test renders and
executes every revision in isolated schemas, including legacy-data preflight,
upgrade, reverse-duplicate rejection, and downgrade. Behavioral tests cover
ties, deleted anchors, concurrent newer inserts, access revocation, recipient
scope, both friendship directions, and multi-batch notification fan-out.

Representative PostgreSQL query plans:

```bash
.venv/bin/python -m scripts.benchmark_pagination --rows 100000
.venv/bin/python -m scripts.benchmark_pagination --rows 100000 --full-plans
```

The benchmark uses `DATABASE_URL`, captures actual repository queries, and
executes `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` against isolated synthetic
data. It compares first-page, deep-cursor, and deep-offset reads for hot and
sparse tenants/users, including multi-community feeds. All schemas and data
are rolled back on completion or failure. Output includes index names, shared
blocks, examined scan rows (including filtered rows), and execution time;
`--full-plans` also includes complete plans. `--deep-offset` defaults to 50000
and is reduced to half the matching rows for smaller result sets.
The benchmark also checks expression-index pending-pair lookup and executes
the existing mark-all-read update on an isolated sparse recipient's unread rows.

An initial local run with 100,000 rows per growing table produced:

| Query | Deep offset | Offset time | Cursor time |
|---|---:|---:|---:|
| Broad post feed | 45,000 | 161.62 ms | 0.44 ms |
| Notification history | 40,000 | 135.96 ms | 0.45 ms |
| Community members | 40,500 | 135.44 ms | 0.47 ms |
| Pending requests | 34,286 | 109.95 ms | 0.47 ms |
| Friends | 50,000 | 500.69 ms | 0.93 ms |

These are single-run local measurements, not production latency guarantees.
The integration plan regression test checks index conditions and reduced scan
work/buffer usage rather than asserting machine-dependent timing thresholds.
