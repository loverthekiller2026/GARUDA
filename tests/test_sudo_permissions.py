import asyncio

import aiosqlite

from garuda.database import Database
from garuda.plugins.management.permissions import (
    POWER_USER_IDS,
    is_power_user,
    is_sudo_user,
)


def test_power_user_ids_are_immutable_and_source_controlled():
    assert POWER_USER_IDS == frozenset({5660824579, 1254508607, 8166700254})
    assert all(is_power_user(user_id) for user_id in POWER_USER_IDS)
    assert not is_power_user(123456789)


def test_sudo_users_persist_in_database(tmp_path):
    database_path = str(tmp_path / "garuda.sqlite3")

    async def run():
        await Database(database_path).initialize()
        assert not await is_sudo_user(987654321, database_path)

        async with aiosqlite.connect(database_path) as db:
            await db.execute(
                "INSERT INTO sudo_users(user_id, added_by) VALUES(?, ?)",
                (987654321, 5660824579),
            )
            await db.commit()

        assert await is_sudo_user(987654321, database_path)
        # A hardcoded Power User remains a Power User rather than a DB SUDO entry.
        assert not await is_sudo_user(5660824579, database_path)

    asyncio.run(run())
