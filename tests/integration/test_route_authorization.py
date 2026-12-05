from __future__ import annotations

from collections.abc import MutableMapping
from typing import Any, cast
from uuid import uuid4

import pytest
from starlette import status

from app.main import app
from app.modules.notifications.api.user_routes import notifications_websocket
from app.shared.auth.jwt import create_access_token
from app.shared.dependencies.content_deps import get_content_service


async def request_status(method: str, path: str, token: str) -> int:
    statuses: list[int] = []

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: MutableMapping[str, Any]) -> None:
        if message["type"] == "http.response.start":
            statuses.append(message["status"])

    await app(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "scheme": "http",
            "method": method,
            "path": path,
            "raw_path": path.encode(),
            "query_string": b"",
            "headers": [(b"authorization", f"Bearer {token}".encode())],
            "server": ("testserver", 80),
            "client": ("testclient", 12345),
        },
        receive,
        send,
    )
    return statuses[0]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/users/me"),
        ("GET", f"/api/v1/users/{uuid4()}"),
        ("GET", "/api/v1/social/friends"),
        ("GET", "/api/v1/communities/roles"),
        ("GET", "/api/v1/notifications"),
        ("DELETE", f"/api/v1/posts/{uuid4()}"),
        ("GET", "/api/v1/posts"),
    ],
)
async def test_user_routes_reject_system_bearer(method: str, path: str) -> None:
    token = create_access_token(uuid4(), audience="system", permissions=["content.posts.delete"])
    assert await request_status(method, path, token) == 401


@pytest.mark.asyncio
async def test_system_routes_reject_user_bearer_and_deny_missing_permission() -> None:
    post_route = f"/api/v1/admin/posts/{uuid4()}"
    user_token = create_access_token(uuid4(), audience="user", permissions=[])
    system_token = create_access_token(uuid4(), audience="system", permissions=[])
    assert await request_status("DELETE", post_route, user_token) == 401
    assert await request_status("DELETE", post_route, system_token) == 403
    assert await request_status("GET", "/api/v1/admins/roles", user_token) == 401
    assert await request_status("GET", "/api/v1/admins/roles", system_token) == 403


@pytest.mark.asyncio
async def test_post_deletion_routes_pass_only_their_intended_authorization() -> None:
    calls: list[tuple[Any, Any, bool]] = []

    class FakeContentService:
        async def delete_post(self, post_id: Any, requester_id: Any, *, can_delete_any: bool) -> None:
            calls.append((post_id, requester_id, can_delete_any))

    app.dependency_overrides[get_content_service] = lambda: FakeContentService()
    post_id = uuid4()
    user_id = uuid4()
    system_id = uuid4()
    try:
        assert await request_status(
            "DELETE", f"/api/v1/posts/{post_id}",
            create_access_token(user_id, audience="user", permissions=[]),
        ) == 204
        assert await request_status(
            "DELETE", f"/api/v1/admin/posts/{post_id}",
            create_access_token(system_id, audience="system", permissions=["content.posts.delete"]),
        ) == 204
    finally:
        app.dependency_overrides.pop(get_content_service, None)
    assert calls == [(post_id, str(user_id), False), (post_id, str(system_id), True)]


@pytest.mark.asyncio
async def test_notifications_websocket_rejects_system_audience() -> None:
    closed: list[int] = []

    class FakeWebSocket:
        async def close(self, *, code: int) -> None:
            closed.append(code)

        async def accept(self) -> None:
            pytest.fail("Wrong-audience WebSocket was accepted")

    token = create_access_token(uuid4(), audience="system", permissions=[])
    await notifications_websocket(cast(Any, FakeWebSocket()), token, cast(Any, object()))
    assert closed == [status.WS_1008_POLICY_VIOLATION]
