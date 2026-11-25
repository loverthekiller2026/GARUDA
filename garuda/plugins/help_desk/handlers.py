from __future__ import annotations

import html

import aiosqlite
from aiogram import Router
from aiogram.enums import ChatMemberStatus
from aiogram.filters import Command
from aiogram.types import Message

router = Router(name="help_desk")
database_path: str | None = None
bot_owner_id: int | None = None


async def _support_group_id() -> int | None:
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT value FROM plugin_settings WHERE chat_id=0 AND plugin='help_desk' AND setting='support_group_id'"
        )
        row = await cursor.fetchone()
    return int(row[0]) if row else None


async def _is_admin(message: Message) -> bool:
    if not message.from_user or message.chat.type not in {"group", "supergroup"}:
        await message.reply("⚠️ Support group admin-മാർക്ക് മാത്രം.")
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


async def _ticket(ticket_id: int):
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT ticket_id, user_id, support_chat_id, subject, status FROM help_tickets WHERE ticket_id=?",
            (ticket_id,),
        )
        return await cursor.fetchone()


@router.message(Command("ticketsetup"))
async def ticket_setup(message: Message) -> None:
    # This setting is global (chat_id=0), so group admins must not be able
    # to redirect every user's support tickets to an arbitrary group.
    if not message.from_user or bot_owner_id is None or message.from_user.id != bot_owner_id:
        await message.reply("⛔ BOT_OWNER_ID configure ചെയ്ത bot owner-ന് മാത്രം support group set ചെയ്യാം.")
        return
    if message.chat.type not in {"group", "supergroup"}:
        await message.reply("⚠️ Support group-ൽ /ticketsetup ഉപയോഗിക്കുക.")
        return
    if not await _is_admin(message):
        return
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            "INSERT INTO plugin_settings(chat_id, plugin, setting, value) VALUES(0, 'help_desk', 'support_group_id', ?) "
            "ON CONFLICT(chat_id, plugin, setting) DO UPDATE SET value=excluded.value",
            (str(message.chat.id),),
        )
        await db.commit()
    await message.reply("🎫 ഈ group GARUDA Help Desk support group ആയി set ചെയ്തു.")


@router.message(Command("ticket"))
async def open_ticket(message: Message) -> None:
    if message.chat.type != "private" or not message.from_user:
        await message.reply("🎫 Ticket DM-ൽ മാത്രം തുറക്കാം. Bot-ന് private message അയയ്ക്കുക.")
        return
    if not database_path:
        await message.answer("❌ Ticket database unavailable.")
        return
    subject = (message.text or "").partition(" ")[2].strip()
    if not subject or len(subject) > 600:
        await message.answer("ഉപയോഗം: <code>/ticket Describe your issue here</code> (600 characters വരെ)")
        return
    support_chat_id = await _support_group_id()
    if support_chat_id is None:
        await message.answer("⚠️ Help Desk support group ഇതുവരെ configure ചെയ്തിട്ടില്ല.")
        return

    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT COUNT(*) FROM help_tickets WHERE user_id=? AND status='open'",
            (message.from_user.id,),
        )
        open_count = int((await cursor.fetchone())[0])
        if open_count >= 3:
            await message.answer("⚠️ ഒരേസമയം പരമാവധി 3 open tickets മാത്രം അനുവദിക്കും. പഴയ ticket close ചെയ്യുക.")
            return
        cursor = await db.execute(
            "INSERT INTO help_tickets(user_id, support_chat_id, subject) VALUES(?, ?, ?)",
            (message.from_user.id, support_chat_id, subject),
        )
        ticket_id = int(cursor.lastrowid)
        await db.execute(
            "INSERT INTO help_ticket_messages(ticket_id, sender_id, sender_type, message_text) VALUES(?, ?, 'user', ?)",
            (ticket_id, message.from_user.id, subject),
        )
        await db.commit()

    try:
        await message.bot.send_message(
            support_chat_id,
            f"🎫 <b>New Support Ticket #{ticket_id}</b>\n"
            f"From: {html.escape(message.from_user.full_name)}\n"
            f"User ID: <code>{message.from_user.id}</code>\n\n"
            f"{html.escape(subject)}\n\n"
            f"Reply: <code>/ticketreply {ticket_id} message</code>\n"
            f"Close: <code>/ticketclose {ticket_id}</code>",
        )
    except Exception as exc:
        # Roll back the orphaned ticket so it does not consume the user's open-ticket quota.
        async with aiosqlite.connect(database_path) as db:
            await db.execute("DELETE FROM help_ticket_messages WHERE ticket_id=?", (ticket_id,))
            await db.execute("DELETE FROM help_tickets WHERE ticket_id=?", (ticket_id,))
            await db.commit()
        await message.answer(
            f"⚠️ Ticket അയയ്ക്കാനായില്ല; create ചെയ്ത record rollback ചെയ്തു: "
            f"<code>{html.escape(str(exc)[:160])}</code>"
        )
        return
    await message.answer(
        f"✅ Ticket <b>#{ticket_id}</b> create ചെയ്തു. Admin reply ഇവിടെ ലഭിക്കും.\n"
        f"കൂടുതൽ വിവരങ്ങൾ അയയ്ക്കാൻ <code>/ticketmsg {ticket_id} message</code> ഉപയോഗിക്കുക."
    )


@router.message(Command("ticketmsg"))
async def user_ticket_message(message: Message) -> None:
    if message.chat.type != "private" or not message.from_user:
        await message.reply("ഈ command DM-ൽ മാത്രം ഉപയോഗിക്കാം.")
        return
    args = (message.text or "").split(maxsplit=2)
    if len(args) < 3 or not args[1].isdigit():
        await message.answer("ഉപയോഗം: <code>/ticketmsg ticket_id your message</code>")
        return
    ticket_id, body = int(args[1]), args[2].strip()
    if not body or len(body) > 600:
        await message.answer("Message 1–600 characters ആയിരിക്കണം.")
        return
    ticket = await _ticket(ticket_id)
    if not ticket or ticket[1] != message.from_user.id:
        await message.answer("❌ Ticket കണ്ടെത്താനായില്ല.")
        return
    if ticket[4] != "open":
        await message.answer("🔒 ഈ ticket close ചെയ്തിട്ടുണ്ട്.")
        return
    try:
        await message.bot.send_message(
            ticket[2],
            f"💬 <b>Ticket #{ticket_id} — User reply</b>\n"
            f"User ID: <code>{message.from_user.id}</code>\n{html.escape(body)}",
        )
        async with aiosqlite.connect(database_path) as db:
            await db.execute(
                "INSERT INTO help_ticket_messages(ticket_id, sender_id, sender_type, message_text) VALUES(?, ?, 'user', ?)",
                (ticket_id, message.from_user.id, body),
            )
            await db.execute(
                "UPDATE help_tickets SET updated_at=CURRENT_TIMESTAMP WHERE ticket_id=?",
                (ticket_id,),
            )
            await db.commit()
        await message.answer(f"✅ Message ticket #{ticket_id}-ലേക്ക് അയച്ചു.")
    except Exception as exc:
        await message.answer(f"❌ അയയ്ക്കാനായില്ല: <code>{html.escape(str(exc)[:160])}</code>")


@router.message(Command("ticketreply"))
async def support_ticket_reply(message: Message) -> None:
    if not await _is_admin(message):
        return
    args = (message.text or "").split(maxsplit=2)
    if len(args) < 3 or not args[1].isdigit():
        await message.reply("ഉപയോഗം: <code>/ticketreply ticket_id your reply</code>")
        return
    ticket_id, body = int(args[1]), args[2].strip()
    if not body or len(body) > 600:
        await message.reply("Reply 1–600 characters ആയിരിക്കണം.")
        return
    ticket = await _ticket(ticket_id)
    if not ticket or ticket[2] != message.chat.id:
        await message.reply("❌ ഈ support group-ൽ ആ ticket ലഭ്യമല്ല.")
        return
    if ticket[4] != "open":
        await message.reply("🔒 Ticket already closed.")
        return
    try:
        await message.bot.send_message(
            ticket[1],
            f"🎫 <b>Support reply — Ticket #{ticket_id}</b>\n{html.escape(body)}",
        )
        async with aiosqlite.connect(database_path) as db:
            await db.execute(
                "INSERT INTO help_ticket_messages(ticket_id, sender_id, sender_type, message_text) VALUES(?, ?, 'admin', ?)",
                (ticket_id, message.from_user.id, body),
            )
            await db.execute(
                "UPDATE help_tickets SET updated_at=CURRENT_TIMESTAMP WHERE ticket_id=?",
                (ticket_id,),
            )
            await db.commit()
        await message.reply(f"✅ Ticket #{ticket_id}-ലേക്ക് reply അയച്ചു.")
    except Exception as exc:
        await message.reply(f"❌ DM അയയ്ക്കാനായില്ല: <code>{html.escape(str(exc)[:160])}</code>")


@router.message(Command("ticketclose"))
async def close_ticket(message: Message) -> None:
    args = (message.text or "").split(maxsplit=1)
    if len(args) < 2 or not args[1].isdigit():
        await message.reply("ഉപയോഗം: <code>/ticketclose ticket_id</code>")
        return
    ticket_id = int(args[1])
    ticket = await _ticket(ticket_id)
    if not ticket:
        await message.reply("❌ Ticket കണ്ടെത്താനായില്ല.")
        return
    if message.chat.type == "private":
        if not message.from_user or ticket[1] != message.from_user.id:
            await message.reply("❌ ഈ ticket നിങ്ങളുടേതല്ല.")
            return
    else:
        if not await _is_admin(message):
            return
        if ticket[2] != message.chat.id:
            await message.reply("❌ ഈ support group-ൽ ആ ticket ലഭ്യമല്ല.")
            return
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            "UPDATE help_tickets SET status='closed', updated_at=CURRENT_TIMESTAMP WHERE ticket_id=?",
            (ticket_id,),
        )
        await db.commit()
    if message.chat.type == "private":
        await message.answer(f"🔒 Ticket #{ticket_id} close ചെയ്തു.")
    else:
        await message.reply(f"🔒 Ticket #{ticket_id} close ചെയ്തു.")
        try:
            await message.bot.send_message(ticket[1], f"🔒 നിങ്ങളുടെ ticket #{ticket_id} close ചെയ്തു.")
        except Exception:
            pass


@router.message(Command("mytickets"))
async def list_my_tickets(message: Message) -> None:
    if message.chat.type != "private" or not message.from_user:
        await message.reply("ഈ command DM-ൽ മാത്രം ഉപയോഗിക്കാം.")
        return
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT ticket_id, subject, status, updated_at FROM help_tickets WHERE user_id=? ORDER BY ticket_id DESC LIMIT 10",
            (message.from_user.id,),
        )
        rows = await cursor.fetchall()
    if not rows:
        await message.answer("📭 നിങ്ങൾക്ക് tickets ഒന്നുമില്ല.")
        return
    lines = ["🎫 <b>Your recent tickets</b>"]
    for ticket_id, subject, status, updated_at in rows:
        lines.append(f"#{ticket_id} — <b>{status.upper()}</b> — {html.escape(subject[:90])}")
    await message.answer("\n".join(lines))
