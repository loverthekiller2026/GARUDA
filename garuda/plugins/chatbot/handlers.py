from __future__ import annotations

import html
import logging
import re
import time

import aiosqlite
from aiogram import F, Router
from aiogram.enums import ChatAction, ChatMemberStatus
from aiogram.dispatcher.event.bases import UNHANDLED
from aiogram.filters import Command
from aiogram.types import Message

router = Router(name="chatbot")
chatbot_service = None
_bot_identity = None
_last_request: dict[tuple[int, int], float] = {}
log = logging.getLogger(__name__)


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


async def _enabled(chat_id: int) -> bool:
    async with aiosqlite.connect(chatbot_service.database_path) as db:
        cursor = await db.execute(
            "SELECT value FROM plugin_settings WHERE chat_id=? AND plugin='chatbot' AND setting='enabled'",
            (chat_id,),
        )
        row = await cursor.fetchone()
    return bool(row and row[0] == "true")


async def _set_enabled(chat_id: int, enabled: bool) -> None:
    async with aiosqlite.connect(chatbot_service.database_path) as db:
        await db.execute(
            "INSERT INTO plugin_settings(chat_id, plugin, setting, value) VALUES(?, 'chatbot', 'enabled', ?) "
            "ON CONFLICT(chat_id, plugin, setting) DO UPDATE SET value=excluded.value",
            (chat_id, "true" if enabled else "false"),
        )
        await db.commit()


async def _respond(message: Message, prompt: str) -> None:
    if message.from_user:
        key = (message.chat.id, message.from_user.id)
        now = time.monotonic()
        if now - _last_request.get(key, 0.0) < 3:
            return
        _last_request[key] = now
    if not prompt.strip():
        await message.reply("എന്താണ് ചോദിക്കാനുള്ളത്?")
        return
    if not chatbot_service or not chatbot_service.configured:
        await message.reply(
            "🤖 Chatbot provider configure ചെയ്തിട്ടില്ല. Railway Variables-ൽ "
            "<code>CHATBOT_API_URL</code>, <code>CHATBOT_API_KEY</code>, "
            "<code>CHATBOT_MODEL</code> ചേർക്കണം."
        )
        return
    try:
        await message.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
        answer = await chatbot_service.generate(message.chat.id, prompt[:4000])
        await message.reply(answer[:4000], parse_mode=None, disable_web_page_preview=True)
    except Exception as exc:
        log.exception("Chatbot request failed")
        await message.reply(f"⚠️ AI reply ലഭിച്ചില്ല: <code>{html.escape(str(exc)[:180])}</code>")


@router.message(Command("chatbot"))
async def chatbot_toggle(message: Message) -> None:
    if not await _admin(message):
        return
    mode = (message.text or "").partition(" ")[2].strip().lower() or "status"
    if mode not in {"on", "off", "status"}:
        await message.reply("ഉപയോഗം: <code>/chatbot on</code>, <code>/chatbot off</code>, <code>/chatbot status</code>")
        return
    if mode != "status":
        await _set_enabled(message.chat.id, mode == "on")
    enabled = await _enabled(message.chat.id)
    await message.reply(
        f"🤖 Group Chatbot: <b>{'ON' if enabled else 'OFF'}</b>\n"
        "Group-ൽ bot-നെ reply ചെയ്യുകയോ @mention ചെയ്യുകയോ ചെയ്താൽ മറുപടി നൽകും."
    )


@router.message(Command("chatreset"))
async def chatbot_reset(message: Message) -> None:
    if message.chat.type in {"group", "supergroup"} and not await _admin(message):
        return
    if not chatbot_service:
        return
    async with aiosqlite.connect(chatbot_service.database_path) as db:
        await db.execute("DELETE FROM chatbot_messages WHERE chat_id=?", (message.chat.id,))
        await db.commit()
    await message.reply("🧹 Conversation history reset ചെയ്തു.")


@router.message(F.chat.type == "private", F.text)
async def private_chat(message: Message) -> None:
    text = message.text or ""
    if text.lstrip().startswith("/"):
        return UNHANDLED
    await _respond(message, text)
    return UNHANDLED


@router.message(F.chat.type.in_({"group", "supergroup"}), F.text)
async def group_chat(message: Message) -> None:
    text = message.text or ""
    if text.lstrip().startswith("/") or not message.from_user:
        return UNHANDLED
    if not await _enabled(message.chat.id):
        return UNHANDLED
    global _bot_identity
    if _bot_identity is None:
        _bot_identity = await message.bot.get_me()
    mentioned = bool(
        _bot_identity.username
        and f"@{_bot_identity.username.casefold()}" in text.casefold()
    )
    replied = bool(
        message.reply_to_message
        and message.reply_to_message.from_user
        and message.reply_to_message.from_user.id == _bot_identity.id
    )
    if not (mentioned or replied):
        return UNHANDLED
    prompt = text
    if mentioned and _bot_identity.username:
        prompt = re.sub(rf"@{re.escape(_bot_identity.username)}\b", "", prompt, flags=re.IGNORECASE).strip()
    await _respond(message, prompt)
    return UNHANDLED
