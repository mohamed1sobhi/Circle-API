# Pagination

## Cursor endpoints

User-facing post, notification, community, membership, and social-graph lists
take `limit` (default 50, range 1–100) and an optional signed `after` cursor.
They return their existing collection field plus `page_info` with
`next_cursor` and `has_more`. The default order is `(created_at DESC, id DESC)`;
the table lists the membership and friend-ID exceptions.

| Endpoint (under `/api/v1`) | Collection | Ordering override |
|---|---|---|
| `GET /posts` | `posts` | — |
| `GET /users/{user_id}/posts` | `posts` | — |
| `GET /communities/{community_id}/posts` | `posts` | — |
| `GET /notifications` | `notifications` | — |
| `GET /communities` | `communities` | — |
| `GET /communities/{community_id}/members` | `members` | `joined_at ASC, id ASC` |
| `GET /social/friends` | `friend_ids` | Friend UUID `ASC` |
| `GET /social/friends/requests/pending` | `requests` | — |

Friend IDs are ordered by UUID rather than by name or friendship recency.

For example, `GET /api/v1/posts?limit=50` can return:

```json
{
  "posts": [],
  "page_info": {
    "next_cursor": null,
    "has_more": false
  }
}
```

For a non-final page, URL-encode the opaque `next_cursor` and pass it as
`after`. Stop when `has_more` is false. Resource identifiers such as
`author_id`, `community_id`, and `user_id` stay in their existing response
envelopes. Cursor endpoints reject `offset`, including `offset=0`, and do
not return exact totals or previous-page cursors.

### Cursor integrity and query behavior

- Cursors contain ordering values, are versioned, and are bound to the
  resource, sort order, and viewer. A pagination-specific HMAC key derived
  from `SECRET_KEY` signs them. Changing `SECRET_KEY` invalidates old cursors.
  Invalid, modified, or cross-resource/viewer cursors return HTTP 422.
- Repositories apply strict keyset predicates and fetch `limit + 1`.
  Services emit at most `limit` items and encode the last emitted row.
  Cursors preserve timestamp microseconds and work even if the anchor row
  has been deleted.
- Authorization, including membership and visibility, is reevaluated per
  page; cursors never grant access. Lists are live rather than cross-request
  snapshots. Refresh the first page for newly inserted posts or notifications;
  access changes can affect later pages.
- `shared/pagination.py` is pure infrastructure. Each owning `_deps.py`
  constructor-injects the paginator. Services describe it with local
  protocols and must not import the concrete implementation. API pagination
  models remain module-owned.

## Offset pagination for administrative roles

`GET /api/v1/admins/roles` orders results by unique role name ascending. It
accepts `limit` (default 50, range 1–100) and `offset` (default 0, nonnegative):

```json
{
  "roles": [],
  "page_info": {
    "limit": 50,
    "offset": 0,
    "next_offset": null,
    "has_more": false
  }
}
```

Use `next_offset` to continue or compute `(page_number - 1) * limit` for numbered
navigation. The fixed community role and permission catalogs are unpaginated.

## Internal batching

- `communities/public/CommunityFacade.list_member_ids()` takes `limit` (default
  500, maximum 1000) and `after`, using the membership keyset. It returns
  `member_ids` plus `page_info`. The notifications client validates the
  response; consumers must exhaust all batches.
- Post notification fan-out is sequential and excludes the author. Batching
  bounds memory without creating a background job or a snapshot of
  recipients; live membership changes can affect later batches.
- The internal user-community list is bounded with cursors and retains
  community-creation-time ordering. The global post feed must get the
  complete accessible-community ID set before querying posts. Do not
  independently paginate that set; doing so breaks the globally ordered
  feed. The ID-set lookup is unsorted, and enumerating a very large access
  set remains a separate scaling concern.
