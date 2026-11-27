from __future__ import annotations

import logging
from aiogram import Router
import aiosqlite
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import ChatPermissions, Message

from .permissions import is_power_user, require_moderation_access

router = Router(name="management")
database_path: str | None = None


async def _is_admin(message: Message) -> bool:
    if not message.from_user or message.chat.type == "private":
        return False
    try:
        member = await message.bot.get_chat_member(message.chat.id, message.from_user.id)
    except TelegramAPIError:
        return False
    return member.status in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}


async def _target(message: Message) -> int | None:
    if message.reply_to_message and message.reply_to_message.from_user:
        return message.reply_to_message.from_user.id
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) == 2 and parts[1].strip().isdigit():
        return int(parts[1].strip())
    return None


async def _guard(message: Message) -> bool:
    return await require_moderation_access(message, database_path)


async def _guard_admin_or_power(message: Message) -> bool:
    if message.chat.type not in {"group", "supergroup"}:
        await message.reply("⚠️ ഈ command group-ൽ മാത്രം ഉപയോഗിക്കാം.")
        return False
    if message.from_user and is_power_user(message.from_user.id):
        return True
    if not await _is_admin(message):
        await message.reply("⛔ ഈ command group admin അല്ലെങ്കിൽ hardcoded Power User-ന് മാത്രം. SUDO-യ്ക്ക് promote/demote അനുമതിയില്ല.")
        return False
    return True


async def _power_user_only(message: Message) -> bool:
    if not message.from_user or not is_power_user(message.from_user.id):
        await message.reply("⛔ ഈ command hardcoded GARUDA Power Users-ന് മാത്രം.")
        return False
    return True


@router.message(Command("addsudo"))
async def add_sudo_user(message: Message) -> None:
    if not await _power_user_only(message):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not parts[1].strip().isdigit():
        await message.reply("ഉപയോഗം: <code>/addsudo USER_ID</code>")
        return
    target = int(parts[1].strip())
    if target <= 0:
        await message.reply("❌ Valid Telegram user ID നൽകുക.")
        return
    if is_power_user(target):
        await message.reply("ℹ️ ഈ user ഇതിനകം immutable Power User ആണ്.")
        return
    async with aiosqlite.connect(database_path or "/data/garuda.sqlite3") as db:
        cursor = await db.execute(
            "INSERT OR IGNORE INTO sudo_users(user_id, added_by) VALUES(?, ?)",
            (target, message.from_user.id),
        )
        await db.commit()
    await message.reply("✅ SUDO user ചേർത്തു." if cursor.rowcount else "ℹ️ ഈ user ഇതിനകം SUDO ആണ്.")


@router.message(Command("delsudo"))
async def delete_sudo_user(message: Message) -> None:
    if not await _power_user_only(message):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not parts[1].strip().isdigit():
        await message.reply("ഉപയോഗം: <code>/delsudo USER_ID</code>")
        return
    target = int(parts[1].strip())
    if is_power_user(target):
        await message.reply("⛔ Hardcoded Power User-നെ command വഴി remove ചെയ്യാൻ കഴിയില്ല.")
        return
    async with aiosqlite.connect(database_path or "/data/garuda.sqlite3") as db:
        cursor = await db.execute("DELETE FROM sudo_users WHERE user_id=?", (target,))
        await db.commit()
    await message.reply("🗑️ SUDO user നീക്കി." if cursor.rowcount else "ℹ️ ഈ user SUDO list-ൽ ഇല്ല.")


@router.message(Command("sudolist"))
async def list_sudo_users(message: Message) -> None:
    if not await _power_user_only(message):
        return
    async with aiosqlite.connect(database_path or "/data/garuda.sqlite3") as db:
        cursor = await db.execute("SELECT user_id, added_at FROM sudo_users ORDER BY added_at DESC")
        rows = await cursor.fetchall()
    lines = ["🛡️ <b>GARUDA SUDO Users</b>", "Immutable Power Users: <b>3</b>"]
    lines.extend(f"• <code>{int(uid)}</code> — added {str(added)[:19]}" for uid, added in rows)
    if not rows:
        lines.append("No dynamic SUDO users.")
    await message.reply("\n".join(lines))


@router.message(Command("sudoinfo"))
async def sudo_user_info(message: Message) -> None:
    if not await _power_user_only(message):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not parts[1].strip().isdigit():
        await message.reply("ഉപയോഗം: <code>/sudoinfo USER_ID</code>")
        return
    target = int(parts[1].strip())
    if is_power_user(target):
        await message.reply(f"⭐ <code>{target}</code> — immutable Power User")
        return
    async with aiosqlite.connect(database_path or "/data/garuda.sqlite3") as db:
        cursor = await db.execute("SELECT added_by, added_at FROM sudo_users WHERE user_id=?", (target,))
        row = await cursor.fetchone()
    if row:
        await message.reply(f"🛡️ <code>{target}</code> — SUDO\nAdded by: <code>{int(row[0])}</code>\nAt: {row[1]}")
    else:
        await message.reply(f"ℹ️ <code>{target}</code> SUDO അല്ല.")


async def _run(message: Message, operation, success: str, action_name: str | None = None, target: int | None = None) -> None:
    try:
        await operation()
        if action_name and target is not None:
            actor = message.from_user
            actor_name = actor.full_name if actor else "Unknown"
            actor_username = f" (@{actor.username})" if actor and actor.username else ""
            logging.getLogger("garuda.activity").info(
                "%s | Admin: %s%s [ID: %s] | User: %s | Group: %s [ID: %s]",
                action_name, actor_name, actor_username, actor.id if actor else "unknown",
                target, message.chat.title or "Unknown", message.chat.id,
            )
        await message.reply(success)
    except TelegramAPIError as exc:
        await message.reply(f"❌ Telegram action പരാജയപ്പെട്ടു: {exc.message[:180]}")


@router.message(Command("ban"))
async def ban_user(message: Message) -> None:
    if not await _guard(message):
        return
    target = await _target(message)
    if not target:
        await message.reply("ഉപയോഗം: ഒരു user-ന്റെ message reply ചെയ്ത് /ban അല്ലെങ്കിൽ /ban USER_ID")
        return
    await _run(message, lambda: message.bot.ban_chat_member(message.chat.id, target), "🔨 User group-ൽ നിന്ന് ban ചെയ്തു.", "🔨 BAN", target)


@router.message(Command("unban"))
async def unban_user(message: Message) -> None:
    if not await _guard(message):
        return
    target = await _target(message)
    if not target:
        await message.reply("ഉപയോഗം: /unban USER_ID")
        return
    await _run(message, lambda: message.bot.unban_chat_member(message.chat.id, target, only_if_banned=True), "✅ User-ന്റെ ban നീക്കി.")


@router.message(Command("mute"))
async def mute_user(message: Message) -> None:
    if not await _guard(message):
        return
    target = await _target(message)
    if not target:
        await message.reply("ഉപയോഗം: message reply ചെയ്ത് /mute അല്ലെങ്കിൽ /mute USER_ID")
        return
    permissions = ChatPermissions(can_send_messages=False, can_send_audios=False,
        can_send_documents=False, can_send_photos=False, can_send_videos=False,
        can_send_video_notes=False, can_send_voice_notes=False, can_send_polls=False,
        can_send_other_messages=False, can_add_web_page_previews=False)
    await _run(message, lambda: message.bot.restrict_chat_member(message.chat.id, target, permissions), "🔇 User mute ചെയ്തു.", "🔇 MUTE", target)


@router.message(Command("unmute"))
async def unmute_user(message: Message) -> None:
    if not await _guard(message):
        return
    target = await _target(message)
    if not target:
        await message.reply("ഉപയോഗം: /unmute USER_ID")
        return
    async def action():
        chat = await message.bot.get_chat(message.chat.id)
        permissions = chat.permissions or ChatPermissions(
            can_send_messages=True, can_send_audios=True,
            can_send_documents=True, can_send_photos=True, can_send_videos=True,
            can_send_video_notes=True, can_send_voice_notes=True, can_send_polls=True,
            can_send_other_messages=True, can_add_web_page_previews=True,
        )
        await message.bot.restrict_chat_member(message.chat.id, target, permissions)
    await _run(message, action, "🔊 User-ന്റെ mute നീക്കി; group default permissions restore ചെയ്തു.")


@router.message(Command("kick"))
async def kick_user(message: Message) -> None:
    if not await _guard(message):
        return
    target = await _target(message)
    if not target:
        await message.reply("ഉപയോഗം: message reply ചെയ്ത് /kick അല്ലെങ്കിൽ /kick USER_ID")
        return
    async def action():
        await message.bot.ban_chat_member(message.chat.id, target)
        await message.bot.unban_chat_member(message.chat.id, target, only_if_banned=True)
    await _run(message, action, "👢 User group-ൽ നിന്ന് kick ചെയ്തു.")


@router.message(Command("purge"))
async def purge_messages(message: Message) -> None:
    if not await _guard(message):
        return
    if not message.reply_to_message:
        await message.reply("നീക്കം ചെയ്യേണ്ട ആദ്യ message-ന് reply ചെയ്ത് /purge ഉപയോഗിക്കുക.")
        return
    start_id = message.reply_to_message.message_id
    end_id = message.message_id
    if end_id - start_id > 100:
        await message.reply("⚠️ ഒരേസമയം പരമാവധി 100 messages മാത്രം purge ചെയ്യാം.")
        return
    try:
        ids = list(range(start_id, end_id + 1))
        await message.bot.delete_messages(message.chat.id, ids)
    except TelegramAPIError as exc:
        await message.reply(f"❌ Purge പരാജയപ്പെട്ടു: {exc.message[:180]}")


@router.message(Command("promote"))
async def promote_user(message: Message) -> None:
    if not await _guard_admin_or_power(message):
        return
    target = await _target(message)
    if not target:
        await message.reply("ഉപയോഗം: user message reply ചെയ്ത് /promote അല്ലെങ്കിൽ /promote USER_ID")
        return
    async def action():
        await message.bot.promote_chat_member(
            message.chat.id, target, can_manage_chat=True,
            can_delete_messages=True, can_restrict_members=True,
            can_invite_users=True, can_pin_messages=True,
        )
    await _run(message, action, "⭐ User-നെ limited permissions ഉള്ള admin ആക്കി.")


@router.message(Command("demote"))
async def demote_user(message: Message) -> None:
    if not await _guard_admin_or_power(message):
        return
    target = await _target(message)
    if not target:
        await message.reply("ഉപയോഗം: /demote USER_ID")
        return
    async def action():
        await message.bot.promote_chat_member(
            message.chat.id, target, can_manage_chat=False,
            can_delete_messages=False, can_restrict_members=False,
            can_invite_users=False, can_pin_messages=False,
            can_promote_members=False, can_change_info=False,
            can_post_messages=False, can_edit_messages=False,
            can_manage_video_chats=False, can_manage_topics=False,
        )
    await _run(message, action, "⬇️ User-ന്റെ admin privileges നീക്കി.")


@router.message(Command("warn"))
async def warn_user(message: Message) -> None:
    if not await _guard(message):
        return
    target = await _target(message)
    if not target:
        await message.reply("ഉപയോഗം: message reply ചെയ്ത് /warn അല്ലെങ്കിൽ /warn USER_ID")
        return
    db_path = database_path or "/data/garuda.sqlite3"
    async with aiosqlite.connect(db_path) as db:
        await db.execute("INSERT INTO user_warnings (chat_id, user_id, reason, issued_by) VALUES (?, ?, ?, ?)", (message.chat.id, target, "Manual admin warning", message.from_user.id if message.from_user else None))
        cursor = await db.execute("SELECT COUNT(*) FROM user_warnings WHERE chat_id=? AND user_id=?", (message.chat.id, target))
        count = (await cursor.fetchone())[0]
        await db.commit()
    await message.answer(f"⚠️ <code>{target}</code>-ന് warning നൽകി. ആകെ warnings: <b>{count}</b>.")


@router.message(Command("warnings"))
async def list_warnings(message: Message) -> None:
    if not await _guard(message):
        return
    target = await _target(message)
    if not target:
        await message.reply("ഒരു user message reply ചെയ്ത് <code>/warnings</code> അല്ലെങ്കിൽ <code>/warnings USER_ID</code> ഉപയോഗിക്കുക.")
        return
    async with aiosqlite.connect(database_path or "/data/garuda.sqlite3") as db:
        cursor = await db.execute(
            "SELECT COUNT(*) FROM user_warnings WHERE chat_id=? AND user_id=?",
            (message.chat.id, target),
        )
        count = int((await cursor.fetchone())[0])
    await message.reply(f"⚠️ User <code>{target}</code> — warnings: <b>{count}</b>")


@router.message(Command("resetwarns"))
async def reset_warnings(message: Message) -> None:
    if not await _guard(message):
        return
    target = await _target(message)
    if not target:
        await message.reply("ഉപയോഗം: <code>/resetwarns USER_ID</code> അല്ലെങ്കിൽ user message reply ചെയ്യുക.")
        return
    async with aiosqlite.connect(database_path or "/data/garuda.sqlite3") as db:
        await db.execute("DELETE FROM user_warnings WHERE chat_id=? AND user_id=?", (message.chat.id, target))
        await db.commit()
    await message.reply(f"🧹 <code>{target}</code>-ന്റെ warnings reset ചെയ്തു.")
