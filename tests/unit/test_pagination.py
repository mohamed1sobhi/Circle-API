from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

import pytest

from app.shared.exceptions.handlers import ValidationError
from app.shared.pagination import CursorPaginator


def test_cursor_preserves_precision_and_does_not_require_anchor_row() -> None:
	paginator = CursorPaginator("test")
	stamp = datetime(2026, 1, 2, 3, 4, 5, 123456, tzinfo=timezone(timedelta(hours=2)))
	rows = [{"id": UUID(int=i), "created_at": stamp} for i in range(3, 0, -1)]
	items, info = paginator.page(rows, 2, "feed:user-a")
	assert items == rows[:2]
	assert paginator.decode(info["next_cursor"], "feed:user-a") == (stamp.astimezone(timezone.utc), UUID(int=2))
	assert paginator.page([], 2, "feed:user-a")[1] == {"has_more": False, "next_cursor": None}
	assert paginator.page(rows[:2], 2, "feed:user-a")[1]["has_more"] is False


def test_cursor_rejects_tampering_cross_scope_and_key_rotation() -> None:
	paginator = CursorPaginator("test")
	_, info = paginator.page([{"friend_id": UUID(int=i)} for i in range(1, 4)], 2, "friends:user-a", time_field=None, id_field="friend_id")
	token = info["next_cursor"]
	assert paginator.decode(token, "friends:user-a", timestamp=False) == UUID(int=2)
	for invalid in ("", "not-a-cursor", token + "extra", token.replace(".", "x.", 1)):
		with pytest.raises(ValidationError):
			paginator.decode(invalid, "friends:user-a", timestamp=False)
	with pytest.raises(ValidationError):
		paginator.decode(token, "friends:user-b", timestamp=False)
	with pytest.raises(ValidationError):
		paginator.decode(token, "friends:user-a")
	with pytest.raises(ValidationError):
		CursorPaginator("rotated").decode(token, "friends:user-a", timestamp=False)


@pytest.mark.parametrize("limit", [0, -1, 101, True, 1.5, "2"])
def test_invalid_page_sizes_are_rejected(limit: Any) -> None:
	with pytest.raises(ValidationError):
		CursorPaginator("test").limit(limit)
