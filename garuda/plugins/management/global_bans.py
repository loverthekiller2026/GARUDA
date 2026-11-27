from __future__ import annotations

import logging
import html

import aiosqlite
from aiogram import Router
from aiogram.dispatcher.event.bases import UNHANDLED
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import ChatMemberUpdated, Message

from .permissions import require_moderation_access

router = Router(name="global_bans")
database_path: str | None = None
_registered_groups: set[int] = set()


async def _admin(message: Message) -> bool:
    return await require_moderation_access(message, database_path)


async def _target(message: Message) -> int | None:
    if message.reply_to_message and message.reply_to_message.from_user:
        return message.reply_to_message.from_user.id
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) >= 2 and parts[1].isdigit():
        return int(parts[1])
    return None


async def _register_group(chat_id: int, title: str) -> None:
    if chat_id in _registered_groups:
        return
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            "INSERT INTO groups(chat_id, title) VALUES(?, ?) "
            "ON CONFLICT(chat_id) DO UPDATE SET title=excluded.title",
            (chat_id, title or ""),
        )
        await db.commit()
    _registered_groups.add(chat_id)


async def _is_globally_banned(user_id: int) -> bool:
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute("SELECT 1 FROM global_bans WHERE user_id=?", (user_id,))
        return await cursor.fetchone() is not None


async def _apply_group_ban(bot, chat_id: int, user_id: int) -> bool:
    """Ban only when not already banned; record only bans GARUDA itself applied."""
    try:
        current = await bot.get_chat_member(chat_id, user_id)
        if current.status == ChatMemberStatus.KICKED:
            return False
    except TelegramAPIError:
        # A failed membership lookup is not proof of an existing ban; attempt the ban.
        pass
    try:
        await bot.ban_chat_member(chat_id, user_id)
    except TelegramAPIError:
        return False
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            "INSERT OR IGNORE INTO global_ban_applied(user_id, chat_id) VALUES(?, ?)",
            (user_id, chat_id),
        )
        await db.commit()
    return True


@router.message(Command("gban"))
async def global_ban(message: Message) -> None:
    if not await _admin(message):
        return
    target = await _target(message)
    if not target:
        await message.reply("ഉപയോഗം: reply ചെയ്ത് <code>/gban reason</code> അല്ലെങ്കിൽ <code>/gban USER_ID reason</code>")
        return
    parts = (message.text or "").split(maxsplit=2)
    if message.reply_to_message:
        reason = " ".join(parts[1:]) if len(parts) > 1 else "Global group ban"
    else:
        reason = parts[2] if len(parts) > 2 else "Global group ban"
    await _register_group(message.chat.id, message.chat.title or "")
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            "INSERT INTO global_bans(user_id, reason, issued_by) VALUES(?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET reason=excluded.reason, issued_by=excluded.issued_by",
            (target, reason[:500], message.from_user.id if message.from_user else None),
        )
        cursor = await db.execute("SELECT chat_id FROM groups")
        groups = [int(row[0]) for row in await cursor.fetchall()]
        await db.commit()

    succeeded = 0
    for chat_id in groups:
        if await _apply_group_ban(message.bot, chat_id, target):
            succeeded += 1
    actor = message.from_user
    actor_name = actor.full_name if actor else "Unknown"
    actor_username = f" (@{actor.username})" if actor and actor.username else ""
    logging.getLogger("garuda.activity").info(
        "🌐 GBAN | Admin: %s%s [ID: %s] | User: %s | Issued in: %s [ID: %s] | Applied: %s/%s groups",
        actor_name, actor_username, actor.id if actor else "unknown", target,
        message.chat.title or "Unknown", message.chat.id, succeeded, len(groups),
    )
    await message.reply(
        f"🌐 Global ban saved for <code>{target}</code>. "
        f"Ban applied in <b>{succeeded}/{len(groups)}</b> tracked groups."
    )


@router.message(Command("ungban"))
async def global_unban(message: Message) -> None:
    if not await _admin(message):
        return
    target = await _target(message)
    if not target:
        await message.reply("ഉപയോഗം: <code>/ungban USER_ID</code>")
        return
    await _register_group(message.chat.id, message.chat.title or "")
    async with aiosqlite.connect(database_path) as db:
        await db.execute("DELETE FROM global_bans WHERE user_id=?", (target,))
        cursor = await db.execute(
            "SELECT chat_id FROM global_ban_applied WHERE user_id=?",
            (target,),
        )
        groups = [int(row[0]) for row in await cursor.fetchall()]
        await db.commit()

    succeeded = 0
    for chat_id in groups:
        try:
            await message.bot.unban_chat_member(chat_id, target, only_if_banned=True)
            async with aiosqlite.connect(database_path) as db:
                await db.execute(
                    "DELETE FROM global_ban_applied WHERE user_id=? AND chat_id=?",
                    (target, chat_id),
                )
                await db.commit()
            succeeded += 1
        except TelegramAPIError:
            continue
    await message.reply(
        f"✅ Global ban registry നീക്കി. GARUDA-applied unban: "
        f"<b>{succeeded}/{len(groups)}</b> groups."
    )


@router.message(Command("gbanlist"))
async def global_ban_list(message: Message) -> None:
    if not await _admin(message):
        return
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT user_id, reason FROM global_bans ORDER BY created_at DESC LIMIT 30"
        )
        rows = await cursor.fetchall()
    if not rows:
        await message.reply("📭 Global ban list ശൂന്യമാണ്.")
        return
    lines = ["🌐 <b>Global Ban List</b>"]
    lines.extend(f"• <code>{int(uid)}</code> — {html.escape(str(reason)[:100])}" for uid, reason in rows)
    await message.reply("\n".join(lines))


@router.my_chat_member()
async def bot_group_membership(update: ChatMemberUpdated) -> None:
    if update.chat.type not in {"group", "supergroup"}:
        return
    status = update.new_chat_member.status
    old_status = update.old_chat_member.status
    if status in {ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}:
        if old_status in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}:
            actor = update.from_user
            actor_name = actor.full_name if actor else "Unknown / invite link"
            actor_username = f" (@{actor.username})" if actor and actor.username else ""
            logging.getLogger("garuda.activity").info(
                "➕ BOT ADDED | Added by: %s%s [ID: %s] | Group: %s [ID: %s]",
                actor_name, actor_username, actor.id if actor else "unknown",
                update.chat.title or "Unknown", update.chat.id,
            )
        await _register_group(update.chat.id, update.chat.title or "")
    elif status in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}:
        _registered_groups.discard(update.chat.id)
        async with aiosqlite.connect(database_path) as db:
            await db.execute("DELETE FROM groups WHERE chat_id=?", (update.chat.id,))
            await db.commit()


@router.chat_member()
async def enforce_global_ban_on_join(update: ChatMemberUpdated) -> None:
    if update.chat.type not in {"group", "supergroup"}:
        return
    user = update.new_chat_member.user
    if user.is_bot or update.new_chat_member.status in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}:
        return
    if await _is_globally_banned(user.id):
        await _apply_group_ban(update.bot, update.chat.id, user.id)


@router.message()
async def register_group_and_enforce(message: Message):
    if message.chat.type not in {"group", "supergroup"}:
        return UNHANDLED
    await _register_group(message.chat.id, message.chat.title or "")
    if message.from_user and not message.from_user.is_bot and await _is_globally_banned(message.from_user.id):
        await _apply_group_ban(message.bot, message.chat.id, message.from_user.id)
        try:
            await message.delete()
        except TelegramAPIError:
            pass
        return None
    return UNHANDLED
