from __future__ import annotations

import aiosqlite
from aiogram import F, Router
from aiogram.enums import ChatMemberStatus
from aiogram.dispatcher.event.bases import UNHANDLED
from aiogram.filters import Command
from aiogram.types import Message

router = Router(name="inactive_members")
database_path: str | None = None
inactive_service = None


async def _admin(message: Message) -> bool:
    if not message.from_user or message.chat.type not in {"group", "supergroup"}:
        await message.reply("⚠️ Group admin-മാർക്ക് മാത്രം.")
        return False
    try:
        member = await message.bot.get_chat_member(message.chat.id, message.from_user.id)
    except Exception:
        await message.reply("❌ Admin permission പരിശോധിക്കാനായില്ല.")
        return False
    if member.status not in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}:
        await message.reply("⛔ Group admin ആയിരിക്കണം.")
        return False
    return True


async def _set_enabled(chat_id: int, enabled: bool) -> None:
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            "INSERT INTO plugin_settings(chat_id, plugin, setting, value) VALUES(?, 'inactive_members', 'enabled', ?) "
            "ON CONFLICT(chat_id, plugin, setting) DO UPDATE SET value=excluded.value",
            (chat_id, "true" if enabled else "false"),
        )
        await db.commit()


@router.message(Command("inactive"))
async def inactive_command(message: Message) -> None:
    if not await _admin(message):
        return
    mode = (message.text or "").partition(" ")[2].strip().lower() or "status"
    if mode not in {"on", "off", "status", "check"}:
        await message.reply("ഉപയോഗം: <code>/inactive on</code>, <code>/inactive off</code>, <code>/inactive status</code>, <code>/inactive check</code>")
        return
    if mode == "on":
        await _set_enabled(message.chat.id, True)
        await message.reply(
            "⏳ Inactive Member Warning ON. ഇനി മുതൽ message അയക്കുന്ന അംഗങ്ങളുടെ activity track ചെയ്യും; "
            "7 ദിവസം കഴിഞ്ഞ് warning നൽകും."
        )
    elif mode == "off":
        await _set_enabled(message.chat.id, False)
        await message.reply("🔕 Inactive Member Warning OFF ചെയ്തു.")
    elif mode == "status":
        async with aiosqlite.connect(database_path) as db:
            cursor = await db.execute(
                "SELECT value FROM plugin_settings WHERE chat_id=? AND plugin='inactive_members' AND setting='enabled'",
                (message.chat.id,),
            )
            row = await cursor.fetchone()
            cursor = await db.execute(
                "SELECT COUNT(*) FROM member_activity WHERE chat_id=?",
                (message.chat.id,),
            )
            count = int((await cursor.fetchone())[0])
        enabled = bool(row and row[0] == "true")
        await message.reply(
            f"⏳ Inactive warnings: <b>{'ON' if enabled else 'OFF'}</b>\n"
            f"Tracked members: <b>{count}</b>"
        )
    else:
        count = await inactive_service.check_chat(message.chat.id)
        await message.reply(f"🔎 Check complete. Warnings sent: <b>{count}</b>")


@router.message(F.chat.type.in_({"group", "supergroup"}))
async def track_activity(message: Message):
    if not database_path or not message.from_user or message.from_user.is_bot:
        return UNHANDLED
    if (message.text or "").lstrip().startswith("/"):
        return UNHANDLED
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT value FROM plugin_settings WHERE chat_id=? AND plugin='inactive_members' AND setting='enabled'",
            (message.chat.id,),
        )
        row = await cursor.fetchone()
        if row and row[0] == "true":
            await db.execute(
                "INSERT INTO member_activity(chat_id, user_id, last_message_at, warned_at) "
                "VALUES(?, ?, datetime('now'), NULL) "
                "ON CONFLICT(chat_id, user_id) DO UPDATE SET last_message_at=datetime('now'), warned_at=NULL",
                (message.chat.id, message.from_user.id),
            )
            await db.commit()
    return UNHANDLED
