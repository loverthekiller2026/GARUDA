from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
import html

import aiosqlite
from aiogram import Bot
from aiogram.enums import ChatMemberStatus

log = logging.getLogger(__name__)


def utc_now_sql() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


class InactiveMemberService:
    def __init__(self, bot: Bot, database_path: str):
        self.bot = bot
        self.database_path = database_path
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        if not self._task or self._task.done():
            self._task = asyncio.create_task(self._run(), name="garuda-inactive-members")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def enabled_chats(self) -> list[int]:
        async with aiosqlite.connect(self.database_path) as db:
            cursor = await db.execute(
                "SELECT chat_id FROM plugin_settings "
                "WHERE plugin='inactive_members' AND setting='enabled' AND value='true'"
            )
            rows = await cursor.fetchall()
        return [int(row[0]) for row in rows]

    async def _run(self) -> None:
        while True:
            try:
                for chat_id in await self.enabled_chats():
                    try:
                        await self.check_chat(chat_id)
                    except asyncio.CancelledError:
                        raise
                    except Exception:
                        log.exception("Inactive member check failed for %s", chat_id)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Inactive member scheduler failed")
            await asyncio.sleep(86400)

    async def check_chat(self, chat_id: int) -> int:
        async with aiosqlite.connect(self.database_path) as db:
            cursor = await db.execute(
                "SELECT user_id FROM member_activity "
                "WHERE chat_id=? AND warned_at IS NULL "
                "AND last_message_at <= datetime('now', '-7 days')",
                (chat_id,),
            )
            rows = await cursor.fetchall()

        warned = 0
        for (user_id_raw,) in rows:
            user_id = int(user_id_raw)
            try:
                member = await self.bot.get_chat_member(chat_id, user_id)
            except Exception as exc:
                log.debug("Could not verify inactive member %s in %s: %s", user_id, chat_id, exc)
                continue

            if member.status in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}:
                should_warn = False
            elif member.status in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}:
                should_warn = False
            elif member.status == ChatMemberStatus.RESTRICTED and not getattr(member, "is_member", False):
                should_warn = False
            else:
                should_warn = True

            now = utc_now_sql()
            if should_warn:
                mention = f'<a href="tg://user?id={user_id}">member</a>'
                try:
                    await self.bot.send_message(
                        chat_id,
                        f"⏳ {mention} കഴിഞ്ഞ 7 ദിവസമായി group-ൽ message അയച്ചിട്ടില്ല. "
                        f"User ID: <code>{user_id}</code>",
                    )
                    warned += 1
                except Exception:
                    log.exception("Could not send inactivity warning in %s", chat_id)
                    continue

            async with aiosqlite.connect(self.database_path) as db:
                await db.execute(
                    "UPDATE member_activity SET warned_at=? WHERE chat_id=? AND user_id=?",
                    (now, chat_id, user_id),
                )
                await db.commit()
        return warned
