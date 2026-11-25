from __future__ import annotations

import aiosqlite
from aiogram import F, Router
from aiogram.enums import ChatMemberStatus
from aiogram.dispatcher.event.bases import UNHANDLED
from aiogram.filters import Command
from aiogram.types import Message

from .service import contains_blocked_word, normalize_text

router = Router(name="spam_words")
database_path: str | None = None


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


async def _set_enabled(chat_id: int, enabled: bool) -> None:
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            "INSERT INTO plugin_settings(chat_id, plugin, setting, value) VALUES(?, 'spam_words', 'enabled', ?) "
            "ON CONFLICT(chat_id, plugin, setting) DO UPDATE SET value=excluded.value",
            (chat_id, "true" if enabled else "false"),
        )
        await db.commit()


async def _get_words(chat_id: int) -> list[str]:
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT word FROM blocked_words WHERE chat_id=? ORDER BY word",
            (chat_id,),
        )
        rows = await cursor.fetchall()
    return [str(row[0]) for row in rows]


@router.message(Command("spamfilter"))
async def spam_filter_command(message: Message) -> None:
    if not await _admin(message):
        return
    if not database_path:
        await message.reply("❌ Spam filter database initialize ചെയ്തിട്ടില്ല.")
        return
    args = (message.text or "").split(maxsplit=1)
    mode = args[1].lower() if len(args) > 1 else "status"
    if mode == "on":
        await _set_enabled(message.chat.id, True)
        await message.reply("🛡️ Spam Words filter ON ചെയ്തു.")
    elif mode == "off":
        await _set_enabled(message.chat.id, False)
        await message.reply("🔕 Spam Words filter OFF ചെയ്തു.")
    elif mode == "status":
        async with aiosqlite.connect(database_path) as db:
            cursor = await db.execute(
                "SELECT value FROM plugin_settings WHERE chat_id=? AND plugin='spam_words' AND setting='enabled'",
                (message.chat.id,),
            )
            row = await cursor.fetchone()
        enabled = bool(row and row[0] == "true")
        words = await _get_words(message.chat.id)
        await message.reply(
            f"🛡️ Spam Filter: <b>{'ON' if enabled else 'OFF'}</b>\n"
            f"Blocked words: <b>{len(words)}</b>"
        )
    else:
        await message.reply("ഉപയോഗം: <code>/spamfilter on</code>, <code>/spamfilter off</code>, <code>/spamfilter status</code>")


@router.message(Command("addbadword"))
async def add_bad_word(message: Message) -> None:
    if not await _admin(message):
        return
    if not database_path:
        await message.reply("❌ Database unavailable.")
        return
    word = (message.text or "").partition(" ")[2].strip()
    normalized = normalize_text(word)
    if not normalized or len(normalized) > 80:
        await message.reply("ഉപയോഗം: <code>/addbadword word or phrase</code> (80 characters വരെ)")
        return
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            "INSERT OR IGNORE INTO blocked_words(chat_id, word, created_by) VALUES(?, ?, ?)",
            (message.chat.id, normalized, message.from_user.id if message.from_user else None),
        )
        await db.commit()
    await message.reply(f"✅ Filter list-ൽ ചേർത്തു: <code>{normalized}</code>")


@router.message(Command("delbadword"))
async def delete_bad_word(message: Message) -> None:
    if not await _admin(message):
        return
    if not database_path:
        await message.reply("❌ Database unavailable.")
        return
    word = normalize_text((message.text or "").partition(" ")[2].strip())
    if not word:
        await message.reply("ഉപയോഗം: <code>/delbadword word or phrase</code>")
        return
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "DELETE FROM blocked_words WHERE chat_id=? AND word=?",
            (message.chat.id, word),
        )
        await db.commit()
    await message.reply("🗑️ Word നീക്കി." if cursor.rowcount else "ഈ word list-ൽ ഇല്ല.")


@router.message(Command("badwords"))
async def list_bad_words(message: Message) -> None:
    if not await _admin(message):
        return
    words = await _get_words(message.chat.id) if database_path else []
    if not words:
        await message.reply("📭 Blocked words list ശൂന്യമാണ്.")
        return
    body = "\n".join(f"• <code>{word}</code>" for word in words[:80])
    await message.reply(f"🧹 <b>Blocked words ({len(words)})</b>\n{body}")


@router.message(F.text | F.caption)
async def moderate_message(message: Message):
    if not database_path or message.chat.type not in {"group", "supergroup"}:
        return UNHANDLED
    text = message.text or message.caption or ""
    if not text or text.lstrip().startswith("/") or not message.from_user:
        return UNHANDLED
    try:
        member = await message.bot.get_chat_member(message.chat.id, message.from_user.id)
    except Exception:
        return UNHANDLED
    if member.status in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}:
        return UNHANDLED

    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT value FROM plugin_settings WHERE chat_id=? AND plugin='spam_words' AND setting='enabled'",
            (message.chat.id,),
        )
        enabled_row = await cursor.fetchone()
        if not enabled_row or enabled_row[0] != "true":
            return UNHANDLED
        cursor = await db.execute(
            "SELECT word FROM blocked_words WHERE chat_id=?",
            (message.chat.id,),
        )
        rows = await cursor.fetchall()
    words = [str(row[0]) for row in rows]
    matched = contains_blocked_word(text, words)
    if not matched:
        return UNHANDLED
    try:
        await message.delete()
    except Exception:
        return UNHANDLED
    await message.bot.send_message(
        message.chat.id,
        f"🧹 Message നീക്കി — blocked language ഉപയോഗിക്കരുത്. User ID: <code>{message.from_user.id}</code>",
    )
