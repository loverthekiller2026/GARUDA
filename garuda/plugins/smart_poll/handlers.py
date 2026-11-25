from __future__ import annotations

import html
import json

import aiosqlite
from aiogram import Router
from aiogram.enums import ChatMemberStatus
from aiogram.filters import Command
from aiogram.types import Message, Poll

from .service import parse_poll_command

router = Router(name="smart_poll")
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


async def _create_poll(message: Message, *, election: bool) -> None:
    if message.chat.type not in {"group", "supergroup"}:
        await message.answer("⚠️ Poll group-ൽ മാത്രം സൃഷ്ടിക്കാം.")
        return
    raw = (message.text or "").partition(" ")[2].strip()
    try:
        question, options = parse_poll_command(raw)
    except ValueError as exc:
        await message.reply(f"ഉപയോഗം: <code>{'/election' if election else '/poll'} Question | Option 1 | Option 2</code>\n{html.escape(str(exc))}")
        return
    try:
        poll_message = await message.bot.send_poll(
            chat_id=message.chat.id,
            question=question,
            options=options,
            is_anonymous=not election,
            allows_multiple_answers=False,
            reply_to_message_id=message.message_id,
        )
        if database_path and poll_message.poll:
            async with aiosqlite.connect(database_path) as db:
                await db.execute(
                    "INSERT OR REPLACE INTO smart_polls(poll_id, chat_id, message_id, question, created_by, is_election) "
                    "VALUES(?, ?, ?, ?, ?, ?)",
                    (
                        poll_message.poll.id,
                        message.chat.id,
                        poll_message.message_id,
                        question,
                        message.from_user.id if message.from_user else None,
                        1 if election else 0,
                    ),
                )
                await db.commit()
    except Exception as exc:
        await message.reply(f"❌ Poll സൃഷ്ടിക്കാനായില്ല: <code>{html.escape(str(exc)[:180])}</code>")


@router.message(Command("poll"))
async def poll_command(message: Message) -> None:
    await _create_poll(message, election=False)


@router.message(Command("election"))
async def election_command(message: Message) -> None:
    if not await _admin(message):
        return
    await _create_poll(message, election=True)


@router.message(Command("pollclose"))
async def close_poll_command(message: Message) -> None:
    if not await _admin(message):
        return
    target = message.reply_to_message
    if not target or not target.poll:
        await message.reply("❗ Close ചെയ്യേണ്ട poll message-ന് reply ചെയ്ത് <code>/pollclose</code> അയയ്ക്കുക.")
        return
    try:
        await message.bot.stop_poll(message.chat.id, target.message_id)
        if database_path:
            async with aiosqlite.connect(database_path) as db:
                await db.execute(
                    "UPDATE smart_polls SET closed=1 WHERE chat_id=? AND message_id=?",
                    (message.chat.id, target.message_id),
                )
                await db.commit()
        await message.reply("🔒 Poll closed.")
    except Exception as exc:
        await message.reply(f"❌ Poll close ചെയ്യാനായില്ല: <code>{html.escape(str(exc)[:180])}</code>")


@router.message(Command("pollinfo"))
async def poll_info_command(message: Message) -> None:
    target = message.reply_to_message
    if not target or not target.poll:
        await message.reply("Poll message-ന് reply ചെയ്ത് <code>/pollinfo</code> അയയ്ക്കുക.")
        return
    poll = target.poll
    total = poll.total_voter_count
    options = [{"text": option.text, "voter_count": option.voter_count} for option in poll.options]
    closed = poll.is_closed
    if database_path:
        async with aiosqlite.connect(database_path) as db:
            cursor = await db.execute(
                "SELECT total_voters, options_json, is_closed FROM smart_poll_results WHERE poll_id=?",
                (poll.id,),
            )
            row = await cursor.fetchone()
        if row:
            total = int(row[0])
            options = json.loads(row[1])
            closed = bool(row[2])
    lines = [f"📊 <b>{html.escape(poll.question)}</b>", f"Votes: <b>{total}</b>"]
    lines.extend(f"• {html.escape(option['text'])} — {option['voter_count']}" for option in options)
    lines.append(f"Status: <b>{'Closed' if closed else 'Open'}</b>")
    await message.reply("\n".join(lines))


@router.poll()
async def save_poll_update(poll: Poll) -> None:
    if not database_path:
        return
    options = [{"text": option.text, "voter_count": option.voter_count} for option in poll.options]
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            "INSERT INTO smart_poll_results(poll_id, total_voters, options_json, is_closed) "
            "VALUES(?, ?, ?, ?) ON CONFLICT(poll_id) DO UPDATE SET "
            "total_voters=excluded.total_voters, options_json=excluded.options_json, "
            "is_closed=excluded.is_closed, updated_at=CURRENT_TIMESTAMP",
            (poll.id, poll.total_voter_count, json.dumps(options, ensure_ascii=False), 1 if poll.is_closed else 0),
        )
        await db.commit()
