# Authentication and authorization

## Token issuance

- `UserService` owns registration, login, access-token issuance, and refresh
  for non-system users stored in `users.users`. It does not manage system
  users, roles, or permissions.
- `AdminService` owns system-user CRUD, login, access-token issuance, refresh,
  and role/permission management for system users stored in `admins.users`.
  It does not call the users module for system-user lifecycle or login.
- Each service enforces its own JWT audience at refresh. A system token cannot
  be used as a user token, or vice versa.

## JWT encoding and decoding

- `shared/auth/jwt.py` contains only pure functions, with no database calls or
  module imports. Keep `create_access_token(...)` and `create_refresh_token(...)`
  separate.
- Validate the payload with the same strict audience-specific Pydantic claim
  model before encoding and after decoding. The only allowed normalization is
  `UUID` to `str` on issuance.
- Every token includes exactly `aud`, `sub`, `permissions: list[str]`, `iat`,
  `exp`, `jti`, and `token_type` (`access` or `refresh`). Reject extra, missing,
  mistyped, or wrong-audience claims. There are no tenant claims.
- `JWTClaims` has `aud="user"` and `permissions=[]` for both token types.
  `SystemJWTClaims` has `aud="system"`; its access tokens contain permissions
  from the admins role/permission model. Its refresh tokens contain
  `permissions=[]`, and permissions are resolved again when issuing access
  tokens.
- `decode_token()` verifies the signature and expiration, validates claims
  against the matching audience model, and returns the validated payload as a
  plain dict. It does not enforce route authorization, permissions, ownership,
  or membership.

## Route guards

- `shared/auth/dependencies.py` must never import any module or
  `shared/dependencies/`.
- `get_current_user` extracts the Bearer token with `HTTPBearer`, decodes and
  validates all claims, enforces `token_type == "access"`, and returns a plain
  claims dict.
- Use the single guard `require_permission(*, audience, permission=None)`.
  It rejects a wrong audience first and raises `ForbiddenError` if a specified
  permission is missing. It never queries the database.
- Every protected route explicitly declares its audience. User-domain routes
  use `require_permission(audience="user")`; system routes use
  `require_permission(audience="system", permission=codename)`.
- System route permission checks rely only on access-token claims; do not
  resolve system permissions from the database at request time. The
  `content.posts.delete` permission derives from the admins role's
  `can_delete_posts` flag.

## Domain authorization

- Resolve `sub` and evaluate domain rules such as ownership, membership, and
  visibility within the owning domain. These decisions belong in the owning
  service and may query the database at request time. Shared auth helpers
  must not evaluate them, including access to community-scoped content.
- Optional-auth content reads accept anonymous viewers or user tokens only.
  Post read access derives from the referenced community's visibility and the
  requester's membership. Until database RLS is authoritative, the content
  service enforces access using these decisions from the communities module's
  public boundary.
