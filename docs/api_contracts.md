# API contracts

## Route layout and registration

- Put module endpoints in `api/user_routes.py` or `api/admin_routes.py`
  according to their audience. Use only the route files the module needs.
  Anonymous endpoints belong in `user_routes.py`.
- Each route file exports its own FastAPI `router`. Module-level `router.py`
  and `routes.py` aggregators are forbidden; `api/__init__.py` must not import
  or aggregate routers.
- `app/modules/router_registry.py` is the single global route registry,
  alongside `model_registry.py`. Its explicit `ROUTER_MODULES` tuple lists
  every route module to register.
- `main.py` registers all routes through `register_routers(app)`, which imports
  the listed modules dynamically and includes each router under `/api/v1`.

## API ownership

- `users/api/` owns non-system user registration, login, refresh, and user
  CRUD/profile operations.
- `admins/api/` owns system-user CRUD, login, refresh, and system role and
  permission assignment or revocation. User and system account routes must
  stay on their respective APIs.
- User and system login and refresh use the same HTTP token-pair envelope.
  Both login endpoints take FastAPI `OAuth2PasswordRequestForm` as input. See the
  [authentication contract](authentication_and_authorization.md#token-issuance)
  for token details.
- `communities/api/` owns community lifecycle and membership workflows,
  including anonymous public community discovery. User validation and lookup in
  those workflows go through the community service's injected `UsersClient`,
  backed by the `users/public/` facade. The API may list the
  [fixed community catalog](database_and_migrations.md#default-and-reference-data)
  and assign seeded roles to members after tenant membership is validated.
- `content/api/` owns community-scoped posts. Post deletion has separate routes:
  `DELETE /api/v1/posts/{post_id}` for user-audience owners and
  `DELETE /api/v1/admin/posts/{post_id}` for system-audience callers with
  `content.posts.delete`. See the [authorization rules](authentication_and_authorization.md)
  for post reads and the source of the system permission.
