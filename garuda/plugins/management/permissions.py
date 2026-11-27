from __future__ import annotations

import aiosqlite
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import TelegramAPIError
from aiogram.types import Message

# Immutable source-controlled superusers. Change these IDs only in source code.
POWER_USER_IDS: frozenset[int] = frozenset({
    5660824579,
    1254508607,
    8166700254,
})


def is_power_user(user_id: int | None) -> bool:
    return user_id is not None and user_id in POWER_USER_IDS


async def is_sudo_user(user_id: int | None, database_path: str | None) -> bool:
    if user_id is None or not database_path or is_power_user(user_id):
        return False
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute("SELECT 1 FROM sudo_users WHERE user_id=?", (user_id,))
        return await cursor.fetchone() is not None


async def has_moderation_access(message: Message, database_path: str | None) -> bool:
    user_id = message.from_user.id if message.from_user else None
    if is_power_user(user_id) or await is_sudo_user(user_id, database_path):
        return message.chat.type in {"group", "supergroup"}
    if not user_id or message.chat.type not in {"group", "supergroup"}:
        return False
    try:
        member = await message.bot.get_chat_member(message.chat.id, user_id)
    except TelegramAPIError:
        return False
    return member.status in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}


async def require_moderation_access(message: Message, database_path: str | None) -> bool:
    if message.chat.type not in {"group", "supergroup"}:
        await message.reply("⚠️ ഈ command group-ൽ മാത്രം ഉപയോഗിക്കാം.")
        return False
    if await has_moderation_access(message, database_path):
        return True
    await message.reply("⛔ Group admin അല്ലെങ്കിൽ GARUDA SUDO/Power User ആയിരിക്കണം.")
    return False
