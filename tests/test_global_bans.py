import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import aiosqlite

from aiogram.enums import ChatMemberStatus

from garuda.database import Database
from garuda.plugins.management import global_bans


def test_global_unban_does_not_claim_or_remove_existing_local_bans(tmp_path):
    async def run():
        path = str(tmp_path / "garuda.sqlite3")
        await Database(path).initialize()
        global_bans.database_path = path
        bot = SimpleNamespace(
            get_chat_member=AsyncMock(return_value=SimpleNamespace(status=ChatMemberStatus.KICKED)),
            ban_chat_member=AsyncMock(),
        )
        applied = await global_bans._apply_group_ban(bot, -1001, 12345)
        assert applied is False
        bot.ban_chat_member.assert_not_awaited()
        async with aiosqlite.connect(path) as db:
            cursor = await db.execute("SELECT COUNT(*) FROM global_ban_applied")
            assert (await cursor.fetchone())[0] == 0

    asyncio.run(run())


def test_global_ban_records_only_groups_where_garuda_applied_the_ban(tmp_path):
    async def run():
        path = str(tmp_path / "garuda.sqlite3")
        await Database(path).initialize()
        global_bans.database_path = path
        bot = SimpleNamespace(
            get_chat_member=AsyncMock(return_value=SimpleNamespace(status=ChatMemberStatus.MEMBER)),
            ban_chat_member=AsyncMock(),
        )
        applied = await global_bans._apply_group_ban(bot, -1002, 54321)
        assert applied is True
        bot.ban_chat_member.assert_awaited_once_with(-1002, 54321)
        async with aiosqlite.connect(path) as db:
            cursor = await db.execute(
                "SELECT user_id, chat_id FROM global_ban_applied"
            )
            assert await cursor.fetchall() == [(54321, -1002)]

    asyncio.run(run())
