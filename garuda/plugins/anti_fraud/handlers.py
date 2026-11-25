from __future__ import annotations

import html
import re

import aiosqlite
from aiogram import F, Router
from aiogram.dispatcher.event.bases import UNHANDLED
from aiogram.enums import ChatMemberStatus
from aiogram.filters import Command
from aiogram.types import Message

from .service import extract_urls

router = Router(name="anti_fraud")
fraud_detector = None
database_path: str | None = None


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
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT value FROM plugin_settings WHERE chat_id=? AND plugin='anti_fraud' AND setting='enabled'",
            (chat_id,),
        )
        row = await cursor.fetchone()
    return bool(row and row[0] == "true")


async def _trusted_domains(chat_id: int) -> set[str]:
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT domain FROM trusted_domains WHERE chat_id=?",
            (chat_id,),
        )
        rows = await cursor.fetchall()
    return {str(row[0]) for row in rows}


@router.message(Command("antifraud"))
async def anti_fraud_command(message: Message) -> None:
    if not await _admin(message):
        return
    args = (message.text or "").split(maxsplit=2)
    mode = args[1].lower() if len(args) > 1 else "status"
    if mode in {"on", "off"}:
        async with aiosqlite.connect(database_path) as db:
            await db.execute(
                "INSERT INTO plugin_settings(chat_id, plugin, setting, value) VALUES(?, 'anti_fraud', 'enabled', ?) "
                "ON CONFLICT(chat_id, plugin, setting) DO UPDATE SET value=excluded.value",
                (message.chat.id, "true" if mode == "on" else "false"),
            )
            await db.commit()
        await message.reply(f"🛡️ Anti-Fraud: <b>{mode.upper()}</b>")
        return
    if mode == "action":
        action = args[2].lower() if len(args) > 2 else ""
        if action not in {"warn", "delete"}:
            await message.reply("ഉപയോഗം: <code>/antifraud action warn</code> അല്ലെങ്കിൽ <code>/antifraud action delete</code>")
            return
        async with aiosqlite.connect(database_path) as db:
            await db.execute(
                "INSERT INTO plugin_settings(chat_id, plugin, setting, value) VALUES(?, 'anti_fraud', 'action', ?) "
                "ON CONFLICT(chat_id, plugin, setting) DO UPDATE SET value=excluded.value",
                (message.chat.id, action),
            )
            await db.commit()
        await message.reply(f"⚙️ Suspicious message action: <b>{action.upper()}</b>")
        return
    if mode == "status":
        enabled = await _enabled(message.chat.id)
        async with aiosqlite.connect(database_path) as db:
            cursor = await db.execute(
                "SELECT value FROM plugin_settings WHERE chat_id=? AND plugin='anti_fraud' AND setting='action'",
                (message.chat.id,),
            )
            row = await cursor.fetchone()
            cursor = await db.execute("SELECT COUNT(*) FROM fraud_events WHERE chat_id=?", (message.chat.id,))
            total = int((await cursor.fetchone())[0])
        await message.reply(
            f"🛡️ Anti-Fraud: <b>{'ON' if enabled else 'OFF'}</b>\n"
            f"Action: <b>{str(row[0]).upper() if row else 'WARN'}</b>\n"
            f"Reports recorded: <b>{total}</b>"
        )
        return
    await message.reply(
        "🛡️ <b>Anti-Fraud</b>\n"
        "<code>/antifraud on|off|status</code>\n"
        "<code>/antifraud action warn|delete</code>\n"
        "<code>/trustdomain add example.com</code>\n"
        "<code>/trustdomain remove example.com</code>\n"
        "<code>/trustdomain list</code>"
    )


@router.message(Command("trustdomain"))
async def trust_domain_command(message: Message) -> None:
    if not await _admin(message):
        return
    args = (message.text or "").split(maxsplit=2)
    mode = args[1].lower() if len(args) > 1 else "list"
    if mode == "list":
        domains = sorted(await _trusted_domains(message.chat.id))
        await message.reply("🌐 <b>Trusted domains</b>\n" + ("\n".join(f"• <code>{html.escape(x)}</code>" for x in domains) if domains else "None"))
        return
    if len(args) < 3:
        await message.reply("ഉപയോഗം: <code>/trustdomain add example.com</code>")
        return
    domain = args[2].strip().lower().rstrip(".")
    domain = re.sub(r"^https?://", "", domain).split("/", 1)[0].split(":", 1)[0]
    if not domain or "." not in domain or " " in domain or len(domain) > 253:
        await message.reply("❌ Domain ശരിയല്ല.")
        return
    if mode == "add":
        async with aiosqlite.connect(database_path) as db:
            await db.execute(
                "INSERT OR IGNORE INTO trusted_domains(chat_id, domain, created_by) VALUES(?, ?, ?)",
                (message.chat.id, domain, message.from_user.id if message.from_user else None),
            )
            await db.commit()
        await message.reply(f"✅ Trusted domain ചേർത്തു: <code>{html.escape(domain)}</code>")
    elif mode == "remove":
        async with aiosqlite.connect(database_path) as db:
            cursor = await db.execute(
                "DELETE FROM trusted_domains WHERE chat_id=? AND domain=?",
                (message.chat.id, domain),
            )
            await db.commit()
        await message.reply("🗑️ Domain നീക്കി." if cursor.rowcount else "Domain list-ൽ ഇല്ല.")
    else:
        await message.reply("ഉപയോഗം: <code>/trustdomain add|remove|list domain</code>")


@router.message(F.text | F.caption)
async def inspect_message(message: Message):
    if not database_path or message.chat.type not in {"group", "supergroup"}:
        return UNHANDLED
    text = message.text or message.caption or ""
    if not text or text.lstrip().startswith("/") or not message.from_user or message.from_user.is_bot:
        return UNHANDLED
    if not await _enabled(message.chat.id):
        return UNHANDLED
    try:
        member = await message.bot.get_chat_member(message.chat.id, message.from_user.id)
    except Exception:
        return UNHANDLED
    if member.status in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}:
        return UNHANDLED

    entities = message.entities if message.text else message.caption_entities
    urls = extract_urls(text, entities)
    if not urls:
        return UNHANDLED
    result = await fraud_detector.analyze(text, urls, await _trusted_domains(message.chat.id))
    if not result:
        return UNHANDLED

    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT value FROM plugin_settings WHERE chat_id=? AND plugin='anti_fraud' AND setting='action'",
            (message.chat.id,),
        )
        row = await cursor.fetchone()
        action = str(row[0]) if row else "warn"

    applied = "warn"
    if action == "delete":
        try:
            await message.delete()
            applied = "delete"
        except Exception:
            applied = "warn"

    reasons = "; ".join(result["reasons"])
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            "INSERT INTO fraud_events(chat_id, user_id, message_id, score, reasons, action) VALUES(?, ?, ?, ?, ?, ?)",
            (message.chat.id, message.from_user.id, message.message_id, result["score"], reasons[:1000], applied),
        )
        await db.commit()

    await message.bot.send_message(
        message.chat.id,
        f"🛡️ <b>GARUDA Anti-Fraud Alert</b>\n"
        f"User ID: <code>{message.from_user.id}</code>\n"
        f"Risk score: <b>{result['score']}</b>\n"
        f"Reason: {html.escape(reasons[:700])}\n"
        f"Action: <b>{applied.upper()}</b>",
    )
    return None if applied == "delete" else UNHANDLED
