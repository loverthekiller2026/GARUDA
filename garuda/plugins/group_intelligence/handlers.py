from __future__ import annotations

from datetime import datetime, timedelta, timezone
import html

import aiosqlite
from aiogram import F, Router
from aiogram.enums import ChatMemberStatus
from aiogram.dispatcher.event.bases import UNHANDLED
from aiogram.filters import Command
from aiogram.types import Message

router = Router(name="group_intelligence")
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


@router.message(Command("intelligence"))
async def intelligence_toggle(message: Message) -> None:
    if not await _admin(message):
        return
    mode = (message.text or "").partition(" ")[2].strip().lower() or "status"
    if mode not in {"on", "off", "status"}:
        await message.reply("ഉപയോഗം: <code>/intelligence on</code>, <code>/intelligence off</code>, <code>/intelligence status</code>")
        return
    if mode != "status":
        async with aiosqlite.connect(database_path) as db:
            await db.execute(
                "INSERT INTO plugin_settings(chat_id, plugin, setting, value) VALUES(?, 'group_intelligence', 'enabled', ?) "
                "ON CONFLICT(chat_id, plugin, setting) DO UPDATE SET value=excluded.value",
                (message.chat.id, "true" if mode == "on" else "false"),
            )
            await db.commit()
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT value FROM plugin_settings WHERE chat_id=? AND plugin='group_intelligence' AND setting='enabled'",
            (message.chat.id,),
        )
        row = await cursor.fetchone()
    enabled = bool(row and row[0] == "true")
    await message.reply(f"📊 Smart Group Intelligence: <b>{'ON' if enabled else 'OFF'}</b>")


@router.message(Command("groupstats"))
async def group_stats(message: Message) -> None:
    if message.chat.type not in {"group", "supergroup"}:
        await message.reply("Group-ൽ മാത്രം.")
        return
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT COALESCE(SUM(message_count),0), COUNT(DISTINCT user_id) "
            "FROM group_daily_stats WHERE chat_id=? AND day >= date('now','-6 days')",
            (message.chat.id,),
        )
        total, active = await cursor.fetchone()
        cursor = await db.execute(
            "SELECT day, SUM(message_count) FROM group_daily_stats "
            "WHERE chat_id=? AND day >= date('now','-6 days') GROUP BY day ORDER BY day",
            (message.chat.id,),
        )
        days = await cursor.fetchall()
    bars = []
    max_count = max((int(row[1]) for row in days), default=1)
    for day, count in days:
        bars.append(f"{day[5:]} {'▰' * max(1, round(int(count) / max_count * 8))} {count}")
    await message.reply(
        "📊 <b>Group Intelligence — Last 7 Days</b>\n"
        f"Messages: <b>{total}</b>\nActive members: <b>{active}</b>\n\n"
        + ("\n".join(bars) if bars else "No tracked activity yet.")
    )


@router.message(Command("topmembers"))
async def top_members(message: Message) -> None:
    if message.chat.type not in {"group", "supergroup"}:
        await message.reply("Group-ൽ മാത്രം.")
        return
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT user_id, SUM(message_count) AS total FROM group_daily_stats "
            "WHERE chat_id=? AND day >= date('now','-6 days') "
            "GROUP BY user_id ORDER BY total DESC LIMIT 10",
            (message.chat.id,),
        )
        rows = await cursor.fetchall()
    if not rows:
        await message.reply("📭 Activity data ഇല്ല. Admin <code>/intelligence on</code> ചെയ്യണം.")
        return
    lines = ["🏆 <b>Top Active Members — 7 Days</b>"]
    for rank, (user_id, count) in enumerate(rows, 1):
        lines.append(f"{rank}. <a href=\"tg://user?id={int(user_id)}\">Member</a> — <b>{count}</b> messages")
    await message.reply("\n".join(lines))


@router.message(F.chat.type.in_({"group", "supergroup"}))
async def track_group_activity(message: Message):
    if not database_path or not message.from_user or message.from_user.is_bot:
        return UNHANDLED
    if (message.text or "").lstrip().startswith("/"):
        return UNHANDLED
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT value FROM plugin_settings WHERE chat_id=? AND plugin='group_intelligence' AND setting='enabled'",
            (message.chat.id,),
        )
        row = await cursor.fetchone()
        if row and row[0] == "true":
            await db.execute(
                "INSERT INTO group_daily_stats(chat_id, user_id, day, message_count) VALUES(?, ?, ?, 1) "
                "ON CONFLICT(chat_id, user_id, day) DO UPDATE SET message_count=message_count+1",
                (message.chat.id, message.from_user.id, day),
            )
            await db.commit()
    return UNHANDLED
