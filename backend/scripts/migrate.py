"""Apply pending SQL migrations in order. Usage: uv run python -m scripts.migrate"""

import asyncio
from pathlib import Path

import asyncpg

from app.config import get_settings

MIGRATIONS = Path(__file__).resolve().parent.parent / "migrations"


async def migrate(database_url: str) -> list[str]:
    connection = await asyncpg.connect(database_url, statement_cache_size=0)
    applied = []
    try:
        async with connection.transaction():
            await connection.execute("select pg_advisory_xact_lock(724100)")
            await connection.execute("create schema if not exists desk")
            await connection.execute(
                "create table if not exists desk.schema_migrations (name text primary key)"
            )
            done = {row["name"] for row in await connection.fetch("select name from desk.schema_migrations")}
            for path in sorted(MIGRATIONS.glob("*.sql")):
                if path.name not in done:
                    await connection.execute(path.read_text(encoding="utf-8"))
                    await connection.execute("insert into desk.schema_migrations values ($1)", path.name)
                    applied.append(path.name)
    finally:
        await connection.close()
    return applied


if __name__ == "__main__":
    names = asyncio.run(migrate(get_settings().database_url))
    print("Applied: " + ", ".join(names) if names else "Already up to date")
