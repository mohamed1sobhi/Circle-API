from collections.abc import AsyncIterator, Iterator
from importlib import import_module
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import create_engine
from sqlalchemy.engine import Connection, URL, make_url
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.schema import CreateSchema

from app.modules.model_registry import MODEL_MODULES
from app.shared.database.base import ALL_METADATA, SCHEMA_NAMES


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[URL]:
	"""Start one disposable PostgreSQL server only for tests that need it."""
	from testcontainers.community.postgres import PostgresContainer

	with PostgresContainer("postgres:18-alpine") as postgres:
		yield make_url(postgres.get_connection_url())


@pytest.fixture
def pg_connection(postgres_url: URL) -> Iterator[Connection]:
	"""Give migration tests an empty database transaction for running their own DDL."""
	engine = create_engine(postgres_url)
	try:
		with engine.connect() as connection:
			transaction = connection.begin()
			try:
				yield connection
			finally:
				transaction.rollback()
	finally:
		engine.dispose()


@pytest_asyncio.fixture
async def pg_session(postgres_url: URL) -> AsyncIterator[AsyncSession]:
	"""Roll back repository changes and test-local schemas, even after service commits."""
	for module in MODEL_MODULES:
		import_module(module)
	prefix = f"test_{uuid4().hex[:12]}"
	schemas = {name: f"{prefix}_{name}" for name in SCHEMA_NAMES}
	engine = create_async_engine(
		postgres_url.set(drivername="postgresql+asyncpg"),
		execution_options={"schema_translate_map": schemas},
	)
	try:
		async with engine.connect() as connection:
			transaction = await connection.begin()
			try:
				for schema in schemas.values():
					await connection.execute(CreateSchema(schema))
				for metadata in ALL_METADATA:
					await connection.run_sync(metadata.create_all)
				async with AsyncSession(
					bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint",
				) as session:
					yield session
			finally:
				await transaction.rollback()
	finally:
		await engine.dispose()
