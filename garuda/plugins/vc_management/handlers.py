from __future__ import annotations

import aiosqlite
from aiogram import Router
from aiogram.enums import ChatMemberStatus
from aiogram.filters import Command
from aiogram.types import Message

router = Router(name="vc_management")
vc_guard_service = None


async def _is_admin(message: Message) -> bool:
    if message.chat.type not in {"group", "supergroup"} or not message.from_user:
        await message.reply("⚠️ ഈ command group admin-മാർക്ക് മാത്രം.")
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


async def _set_setting(chat_id: int, key: str, value: str) -> None:
    async with aiosqlite.connect(vc_guard_service.database_path) as db:
        await db.execute(
            "INSERT INTO plugin_settings(chat_id, plugin, setting, value) VALUES(?, 'vc_management', ?, ?) "
            "ON CONFLICT(chat_id, plugin, setting) DO UPDATE SET value=excluded.value",
            (chat_id, key, value),
        )
        await db.commit()


async def _get_setting(chat_id: int, key: str, default: str) -> str:
    async with aiosqlite.connect(vc_guard_service.database_path) as db:
        cursor = await db.execute(
            "SELECT value FROM plugin_settings WHERE chat_id=? AND plugin='vc_management' AND setting=?",
            (chat_id, key),
        )
        row = await cursor.fetchone()
    return str(row[0]) if row else default


@router.message(Command("vcguard"))
async def vc_guard_command(message: Message) -> None:
    if not await _is_admin(message):
        return
    if vc_guard_service is None:
        await message.reply("❌ VC Guard service initialize ചെയ്തിട്ടില്ല.")
        return

    args = (message.text or "").split(maxsplit=2)
    action = args[1].lower() if len(args) > 1 else "help"
    chat_id = message.chat.id

    if action in {"help", ""}:
        await message.reply(
            "🛡️ <b>GARUDA VC Guard</b>\n"
            "<code>/vcguard on</code> — enable monitoring\n"
            "<code>/vcguard off</code> — disable monitoring\n"
            "<code>/vcguard action warn</code> — alert admins in group\n"
            "<code>/vcguard action ban</code> — ban non-members from group\n"
            "<code>/vcguard status</code> — current settings"
        )
        return

    if action == "on":
        client = vc_guard_service.client
        if not client or not client.is_connected:
            await message.reply(
                "⚠️ VC Guard-ന് Pyrogram user session വേണം. Railway Variables-ൽ "
                "<code>PYROGRAM_API_ID</code>, <code>PYROGRAM_API_HASH</code>, "
                "<code>PYROGRAM_SESSION_STRING</code> ചേർക്കുക."
            )
            return
        await _set_setting(chat_id, "enabled", "true")
        await message.reply(
            "🛡️ VC Guard <b>ON</b>. Voice Chat participants ഓരോ 8 സെക്കൻഡിലും പരിശോധിക്കും. "
            "അംഗമല്ലാത്തവരെ join ചെയ്തതിന് ശേഷമാണ് കണ്ടെത്തുക."
        )
        return

    if action == "off":
        await _set_setting(chat_id, "enabled", "false")
        await message.reply("🔕 VC Guard OFF ചെയ്തു.")
        return

    if action == "status":
        enabled = await _get_setting(chat_id, "enabled", "false")
        mode = await _get_setting(chat_id, "action", "warn")
        await message.reply(
            "🛡️ <b>VC Guard Status</b>\n"
            f"Monitoring: <b>{'ON' if enabled == 'true' else 'OFF'}</b>\n"
            f"Action: <b>{mode.upper()}</b>\n"
            "Detection: active Voice Chat participants only"
        )
        return

    if action == "action":
        mode = args[2].lower() if len(args) > 2 else ""
        if mode not in {"warn", "ban"}:
            await message.reply("ഉപയോഗം: <code>/vcguard action warn</code> അല്ലെങ്കിൽ <code>/vcguard action ban</code>")
            return
        await _set_setting(chat_id, "action", mode)
        if mode == "ban":
            await message.reply(
                "🚫 Action BAN ആയി. Bot-ന് <b>Ban Users</b> admin permission ഉണ്ടായിരിക്കണം; "
                "ban പരാജയപ്പെട്ടാൽ group-ൽ alert അയക്കും."
            )
        else:
            await message.reply("⚠️ Action WARN ആയി. Unauthorized participant-ന്റെ User ID group-ൽ കാണിക്കും.")
        return

    await message.reply("Unknown option. <code>/vcguard</code> അയച്ച് help കാണുക.")
