from collections.abc import Awaitable, Callable, Iterator
from typing import Any
from unittest.mock import Mock
from uuid import UUID

import pytest
from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession
from sqlalchemy.sql import Select, Update

from app.modules.communities.repositories.repository import CommunityRepository
from app.modules.content.repositories.repository import ContentRepository
from app.modules.notifications.repositories.repository import NotificationRepository
from app.modules.social_graph.models.models import Friendship
from app.modules.social_graph.repositories.repository import SocialGraphRepository


VIEWER = UUID("80000000-0000-0000-0000-000000000000")
SPARSE_USER = UUID(int=1)
BUSY_COMMUNITY = UUID(int=1)
QUIET_COMMUNITY = UUID(int=2)


async def load_plan_test_rows(connection: AsyncConnection) -> None:
	schemas = connection.sync_connection.get_execution_options()["schema_translate_map"]
	communities = schemas["communities"]
	content = schemas["content"]
	notifications = schemas["notifications"]
	social = schemas["social_graph"]
	row_id = "lpad(to_hex(g), 32, '0')::uuid"
	timestamp = "TIMESTAMPTZ '2026-01-01 00:00:00+00' + (g / 5) * INTERVAL '1 second'"
	community_id = f"""CASE WHEN g % 5 <> 0 THEN '{BUSY_COMMUNITY}'::uuid
		ELSE lpad(to_hex((g / 5) % 100 + 2), 32, '0')::uuid END"""
	recipient = f"""CASE WHEN g % 100 = 0 THEN '{SPARSE_USER}'::uuid
		WHEN g % 5 <> 0 THEN '{VIEWER}'::uuid ELSE md5('recipient-' || g % 100)::uuid END"""
	# Timestamp ties and uneven distributions exercise both busy and sparse seeks.
	for statement in (
		f"""INSERT INTO {communities}.communities (id, name, owner_id, visibility, created_at)
		SELECT {row_id}, 'Community ' || g, '{VIEWER}', CASE WHEN g % 5 = 0 THEN 'private' ELSE 'public' END,
			{timestamp} FROM generate_series(1, 1000) g""",
		f"""INSERT INTO {communities}.community_roles (id, name, can_manage_members, can_read_roles)
		VALUES ('{BUSY_COMMUNITY}', 'member', false, false)""",
		f"""INSERT INTO {content}.posts (id, author_id, community_id, body, created_at, updated_at, is_deleted)
		SELECT {row_id}, CASE WHEN g % 25 = 1 THEN '{SPARSE_USER}'::uuid ELSE md5('author-' || g % 200)::uuid END,
			{community_id}, repeat('Post body. ', 16), {timestamp}, {timestamp}, g % 7 = 0
		FROM generate_series(1, 10000) g""",
		f"""INSERT INTO {notifications}.notifications (id, recipient_id, type, payload, is_read, created_at)
		SELECT {row_id}, {recipient}, 'post_created', '{{}}'::jsonb, g % 4 <> 0, {timestamp}
		FROM generate_series(1, 10000) g""",
		f"""INSERT INTO {communities}.community_members (id, user_id, community_id, role_id, joined_at)
		SELECT {row_id}, {row_id}, {community_id}, '{BUSY_COMMUNITY}', {timestamp}
		FROM generate_series(1, 10000) g""",
		f"""INSERT INTO {social}.friend_requests (id, requester_id, receiver_id, status, created_at, updated_at)
		SELECT {row_id}, {row_id}, {recipient},
			CASE WHEN g % 7 = 0 THEN 'REJECTED' ELSE 'PENDING' END, {timestamp}, {timestamp}
		FROM generate_series(1, 10000) g""",
		f"""INSERT INTO {social}.friendships (user_low, user_high, created_at)
		SELECT least(md5(g::text)::uuid, '{VIEWER}'), greatest(md5(g::text)::uuid, '{VIEWER}'), {timestamp}
		FROM generate_series(1, 10000) g""",
	):
		await connection.exec_driver_sql(statement)
	await connection.exec_driver_sql(
		f"ANALYZE {communities}.communities, {communities}.community_members, {content}.posts, "
		f"{notifications}.notifications, {social}.friend_requests, {social}.friendships"
	)


async def explain(connection: AsyncConnection, statement: Select[Any] | Update) -> dict[str, Any]:
	schemas = connection.sync_connection.get_execution_options()["schema_translate_map"]
	sql = statement.compile(
		dialect=connection.dialect, schema_translate_map=schemas,
		render_schema_translate=True, compile_kwargs={"literal_binds": True},
	)
	result = await connection.exec_driver_sql(f"EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) {sql}")
	return result.scalar_one()[0]["Plan"]


def plan_nodes(plan: dict[str, Any]) -> Iterator[dict[str, Any]]:
	yield plan
	for child in plan.get("Plans", []):
		yield from plan_nodes(child)


def scan_rows(plan: dict[str, Any]) -> int:
	return sum(
		(node["Actual Rows"] + node.get("Rows Removed by Filter", 0) + node.get("Rows Removed by Index Recheck", 0))
		* node["Actual Loops"]
		for node in plan_nodes(plan)
		if "Scan" in node["Node Type"]
	)


def shared_blocks(plan: dict[str, Any]) -> int:
	return plan.get("Shared Hit Blocks", 0) + plan.get("Shared Read Blocks", 0)


async def capture_select(
	session: Mock, query: Callable[..., Awaitable[Any]], *args: Any,
) -> Select[Any]:
	session.scalars.reset_mock()
	await query(*args)
	session.scalars.assert_awaited_once()
	return session.scalars.await_args.args[0]


@pytest.mark.asyncio
async def test_representative_explain_plans_seek_instead_of_skipping(pg_session: AsyncSession) -> None:
	connection = await pg_session.connection()
	await load_plan_test_rows(connection)

	# Capture the repositories' statements, then run EXPLAIN against the real database.
	capture = Mock(spec=AsyncSession)
	scalar_result = Mock()
	scalar_result.all.return_value = []
	capture.scalars.return_value = scalar_result
	capture.scalar.return_value = None
	content = ContentRepository(capture)
	notifications = NotificationRepository(capture)
	communities = CommunityRepository(capture)
	social = SocialGraphRepository(capture)

	limit = 51
	accessible = [UUID(int=i) for i in range(1, 101) if i % 5 != 0]
	cases = (
		("community_posts", content.get_community_posts, (BUSY_COMMUNITY,), "created_at"),
		("community_posts_sparse", content.get_community_posts, (QUIET_COMMUNITY,), "created_at"),
		("author_posts_sparse", content.get_user_posts, (SPARSE_USER, accessible), "created_at"),
		("feed_broad", content.get_feed, (accessible,), "created_at"),
		("notifications", notifications.get_for_user, (VIEWER,), "created_at"),
		("notifications_sparse", notifications.get_for_user, (SPARSE_USER,), "created_at"),
		("public_communities", communities.list_public, (), "created_at"),
		("members", communities.list_members, (BUSY_COMMUNITY,), "joined_at"),
		("pending_requests", social.get_pending_requests, (VIEWER,), "created_at"),
		("pending_requests_sparse", social.get_pending_requests, (SPARSE_USER,), "created_at"),
		("friends", social.get_friends, (VIEWER,), "friend_id"),
	)
	for name, query, args, order_field in cases:
		first_page = await capture_select(capture, query, *args, limit, None)
		baseline = first_page.limit(None)
		if name == "friends":
			# The non-keyset baseline sorts both directions before applying offset.
			friend_id = case((Friendship.user_low == VIEWER, Friendship.user_high), else_=Friendship.user_low)
			baseline = (
				select(friend_id.label("friend_id"))
				.where(or_(Friendship.user_low == VIEWER, Friendship.user_high == VIEWER))
				.order_by(friend_id)
			)
		count = await pg_session.scalar(select(func.count()).select_from(baseline.order_by(None).subquery()))
		assert count is not None and count > 1, name
		offset = count // 2
		columns = baseline.selected_columns
		anchor_columns = (columns.friend_id,) if name == "friends" else (columns[order_field], columns.id)
		anchor_row = (await pg_session.execute(
			baseline.with_only_columns(*anchor_columns).offset(offset - 1).limit(1)
		)).one()
		anchor = anchor_row[0] if name == "friends" else tuple(anchor_row)
		cursor_statement = await capture_select(capture, query, *args, limit, anchor)
		cursor_plan = await explain(connection, cursor_statement)
		assert any("Index Name" in node for node in plan_nodes(cursor_plan)), (name, cursor_plan)

		if name in {"notifications", "members", "pending_requests", "public_communities"}:
			assert any("ROW(" in node.get("Index Cond", "") for node in plan_nodes(cursor_plan)), (name, cursor_plan)
		if name in {"community_posts", "feed_broad", "notifications", "members", "pending_requests", "friends"}:
			offset_plan = await explain(connection, baseline.offset(offset).limit(limit))
			assert scan_rows(cursor_plan) < scan_rows(offset_plan) / 10, name
			assert shared_blocks(cursor_plan) < shared_blocks(offset_plan), name

	await social.get_pending_request_for_pair(VIEWER, SPARSE_USER)
	pair_plan = await explain(connection, capture.scalar.await_args.args[0])
	assert any(node.get("Index Name") == "uq_friend_requests_pending_pair" for node in plan_nodes(pair_plan))

	await notifications.mark_all_read(SPARSE_USER)
	unread_plan = await explain(connection, capture.execute.await_args.args[0])
	assert any(node.get("Index Name") == "ix_notifications_unread_recipient" for node in plan_nodes(unread_plan))
