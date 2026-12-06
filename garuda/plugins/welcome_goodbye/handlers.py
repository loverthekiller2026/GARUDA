from __future__ import annotations

import asyncio
import logging

import aiosqlite
from aiogram import F, Router
from aiogram.enums import ChatMemberStatus
from aiogram.dispatcher.event.bases import UNHANDLED
from aiogram.filters import Command
from aiogram.types import ChatMemberUpdated, Message

from .service import render_template

router = Router(name="welcome_goodbye")
database_path: str | None = None
log = logging.getLogger(__name__)
WELCOME_GOODBYE_DELETE_AFTER = 5


async def _admin(message: Message) -> bool:
    if message.chat.type not in {"group", "supergroup"} or not message.from_user:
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


async def _set(chat_id: int, key: str, value: str) -> None:
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            "INSERT INTO plugin_settings(chat_id, plugin, setting, value) VALUES(?, 'welcome_goodbye', ?, ?) "
            "ON CONFLICT(chat_id, plugin, setting) DO UPDATE SET value=excluded.value",
            (chat_id, key, value),
        )
        await db.commit()


async def _get(chat_id: int, key: str, default: str = "") -> str:
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT value FROM plugin_settings WHERE chat_id=? AND plugin='welcome_goodbye' AND setting=?",
            (chat_id, key),
        )
        row = await cursor.fetchone()
    return str(row[0]) if row else default


@router.message(Command("setwelcome"))
async def set_welcome(message: Message) -> None:
    if not await _admin(message):
        return
    value = (message.text or "").partition(" ")[2].strip()
    if not value or len(value) > 3500:
        await message.reply(
            "ഉപയോഗം: <code>/setwelcome 🎉 Welcome {full_name} to {chat_title}!</code>\n"
            "Placeholders: <code>{first_name}</code>, <code>{full_name}</code>, "
            "<code>{username}</code>, <code>{user_id}</code>, <code>{chat_title}</code>"
        )
        return
    await _set(message.chat.id, "welcome_text", value)
    await message.reply("✅ Welcome message save ചെയ്തു.")


@router.message(Command("setgoodbye"))
async def set_goodbye(message: Message) -> None:
    if not await _admin(message):
        return
    value = (message.text or "").partition(" ")[2].strip()
    if not value or len(value) > 3500:
        await message.reply(
            "ഉപയോഗം: <code>/setgoodbye 👋 {first_name} left {chat_title}.</code>\n"
            "Placeholders: <code>{first_name}</code>, <code>{full_name}</code>, "
            "<code>{username}</code>, <code>{user_id}</code>, <code>{chat_title}</code>"
        )
        return
    await _set(message.chat.id, "goodbye_text", value)
    await message.reply("✅ Goodbye message save ചെയ്തു.")


@router.message(Command("welcome"))
async def welcome_toggle(message: Message) -> None:
    if not await _admin(message):
        return
    mode = (message.text or "").partition(" ")[2].strip().lower()
    if mode not in {"on", "off", "status"}:
        await message.reply("ഉപയോഗം: <code>/welcome on</code>, <code>/welcome off</code>, <code>/welcome status</code>")
        return
    if mode != "status":
        await _set(message.chat.id, "welcome_enabled", "true" if mode == "on" else "false")
    current = await _get(message.chat.id, "welcome_enabled", "false")
    await message.reply(f"👋 Welcome messages: <b>{'ON' if current == 'true' else 'OFF'}</b>")


@router.message(Command("goodbye"))
async def goodbye_toggle(message: Message) -> None:
    if not await _admin(message):
        return
    mode = (message.text or "").partition(" ")[2].strip().lower()
    if mode not in {"on", "off", "status"}:
        await message.reply("ഉപയോഗം: <code>/goodbye on</code>, <code>/goodbye off</code>, <code>/goodbye status</code>")
        return
    if mode != "status":
        await _set(message.chat.id, "goodbye_enabled", "true" if mode == "on" else "false")
    current = await _get(message.chat.id, "goodbye_enabled", "false")
    await message.reply(f"👋 Goodbye messages: <b>{'ON' if current == 'true' else 'OFF'}</b>")


def _is_member(member) -> bool:
    if member.status in {ChatMemberStatus.CREATOR, ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.MEMBER}:
        return True
    if member.status == ChatMemberStatus.RESTRICTED:
        return bool(getattr(member, "is_member", False))
    return False


@router.chat_member()
async def member_update(update: ChatMemberUpdated) -> None:
    if not database_path or update.chat.type not in {"group", "supergroup"}:
        return UNHANDLED
    old_member = _is_member(update.old_chat_member)
    new_member = _is_member(update.new_chat_member)
    user = update.new_chat_member.user
    if user.is_bot:
        return UNHANDLED
    if not old_member and new_member:
        if await _get(update.chat.id, "welcome_enabled", "false") != "true":
            return UNHANDLED
        template = await _get(
            update.chat.id,
            "welcome_text",
            "🎉 Welcome {full_name} to <b>{chat_title}</b>!",
        )
    elif old_member and not new_member:
        if await _get(update.chat.id, "goodbye_enabled", "false") != "true":
            return UNHANDLED
        template = await _get(
            update.chat.id,
            "goodbye_text",
            "👋 {first_name} left <b>{chat_title}</b>.",
        )
    else:
        return UNHANDLED
    username = f"@{user.username}" if user.username else "No username"
    text = render_template(
        template,
        first_name=user.first_name or "Member",
        full_name=user.full_name or user.first_name or "Member",
        username=username,
        user_id=user.id,
        chat_title=update.chat.title or "this group",
    )
    try:
        sent = await update.bot.send_message(update.chat.id, text, disable_web_page_preview=True)
        asyncio.create_task(_delete_after_delay(sent, WELCOME_GOODBYE_DELETE_AFTER))
    except Exception:
        # Bad custom HTML or missing send permission should not break update polling.
        return UNHANDLED
    return UNHANDLED


async def _delete_after_delay(message: Message, delay: int = WELCOME_GOODBYE_DELETE_AFTER) -> None:
    """Delete temporary welcome/goodbye notes after the configured delay."""
    await asyncio.sleep(delay)
    try:
        await message.delete()
    except Exception as exc:
        log.debug("Could not auto-delete welcome/goodbye message %s: %s", message.message_id, exc)


@router.message(
    F.new_chat_members
    | F.left_chat_member
    | F.new_chat_title
    | F.new_chat_photo
    | F.delete_chat_photo
    | F.pinned_message
    | F.video_chat_started
    | F.video_chat_ended
    | F.video_chat_scheduled
    | F.video_chat_participants_invited
    | F.forum_topic_created
    | F.forum_topic_closed
    | F.forum_topic_reopened
)
async def delete_telegram_service_message(message: Message) -> None:
    """Remove Telegram-generated service messages from groups."""
    if message.chat.type not in {"group", "supergroup"}:
        return
    try:
        await message.delete()
    except Exception as exc:
        log.debug("Could not delete Telegram service message %s in %s: %s", message.message_id, message.chat.id, exc)
