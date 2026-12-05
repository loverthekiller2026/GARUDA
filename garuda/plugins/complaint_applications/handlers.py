from __future__ import annotations

import html

import aiosqlite
from aiogram import F, Router
from aiogram.enums import ChatMemberStatus
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

router = Router(name="complaint_applications")
database_path: str | None = None
support_channel_url: str | None = None
MAX_PDF_BYTES = 10 * 1024 * 1024


async def _support_group_id() -> int | None:
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT value FROM plugin_settings WHERE chat_id=0 AND plugin='help_desk' AND setting='support_group_id'"
        )
        row = await cursor.fetchone()
    return int(row[0]) if row else None


async def _is_support_admin(bot, chat_id: int, user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id, user_id)
    except Exception:
        return False
    return member.status in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}


async def _draft(user_id: int):
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT case_id, subject, status FROM complaint_cases WHERE user_id=? AND status='draft' ORDER BY case_id DESC LIMIT 1",
            (user_id,),
        )
        return await cursor.fetchone()


async def _case(case_id: int):
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT case_id, user_id, support_chat_id, subject, status FROM complaint_cases WHERE case_id=?",
            (case_id,),
        )
        return await cursor.fetchone()


def _authority_keyboard(case_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Accept", callback_data=f"complaint:accept:{case_id}"),
            InlineKeyboardButton(text="❌ Reject", callback_data=f"complaint:reject:{case_id}"),
        ],
        [InlineKeyboardButton(text="⚖️ Record action", callback_data=f"complaint:action:{case_id}")],
    ])


@router.message(Command("complaint"))
async def start_complaint(message: Message) -> None:
    if message.chat.type != "private" or not message.from_user:
        await message.reply("📄 അപേക്ഷ GARUDA-യുടെ private DM-ൽ മാത്രം സമർപ്പിക്കാം.")
        return
    support_chat_id = await _support_group_id()
    if support_chat_id is None:
        await message.answer("⚠️ Support group configure ചെയ്തിട്ടില്ല. പിന്നീട് വീണ്ടും ശ്രമിക്കുക.")
        return
    existing = await _draft(message.from_user.id)
    if existing:
        await message.answer(
            f"📝 നിങ്ങളുടെ draft അപേക്ഷ #{existing[0]} നിലവിലുണ്ട്. PDF, പരമാവധി 3 screenshots അയച്ച് /submitcomplaint ഉപയോഗിക്കുക."
        )
        return
    subject = (message.text or "").partition(" ")[2].strip()[:180] or "Complaint / Application"
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "INSERT INTO complaint_cases(user_id, support_chat_id, subject, status) VALUES(?, ?, ?, 'draft')",
            (message.from_user.id, support_chat_id, subject),
        )
        case_id = int(cursor.lastrowid)
        await db.commit()
    await message.answer(
        f"📄 <b>Application draft #{case_id} created</b>\n\n"
        "1. ഒരു PDF application അയയ്ക്കുക (പരമാവധി 10 MB).\n"
        "2. Evidence screenshots പരമാവധി 3 എണ്ണം photo ആയി അയയ്ക്കാം.\n"
        "3. എല്ലാം ചേർത്ത ശേഷം <code>/submitcomplaint</code> അയയ്ക്കുക.\n"
        "നിർത്താൻ <code>/cancelcomplaint</code> ഉപയോഗിക്കുക.\n\n"
        "Submit ചെയ്യുമ്പോൾ ഈ ഫയലുകൾ configured Support Group-ലേക്ക് അയയ്ക്കും."
    )


@router.message(Command("cancelcomplaint"))
async def cancel_complaint(message: Message) -> None:
    if message.chat.type != "private" or not message.from_user:
        return
    draft = await _draft(message.from_user.id)
    if not draft:
        await message.answer("📭 Cancel ചെയ്യാനുള്ള draft ഇല്ല.")
        return
    async with aiosqlite.connect(database_path) as db:
        await db.execute("DELETE FROM complaint_attachments WHERE case_id=?", (draft[0],))
        await db.execute("DELETE FROM complaint_cases WHERE case_id=? AND user_id=? AND status='draft'",
                         (draft[0], message.from_user.id))
        await db.commit()
    await message.answer("🗑️ Draft അപേക്ഷ cancel ചെയ്തു.")


@router.message(F.document)
async def collect_pdf(message: Message) -> None:
    if message.chat.type != "private" or not message.from_user:
        return
    draft = await _draft(message.from_user.id)
    if not draft:
        return
    document = message.document
    if not document or document.mime_type != "application/pdf" or not (document.file_name or "").lower().endswith(".pdf"):
        await message.reply("⚠️ PDF format മാത്രം സ്വീകരിക്കും. ഒരു PDF application അയയ്ക്കുക.")
        return
    if document.file_size and document.file_size > MAX_PDF_BYTES:
        await message.reply("⚠️ PDF 10 MB-ൽ താഴെയായിരിക്കണം.")
        return
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT COUNT(*) FROM complaint_attachments WHERE case_id=? AND kind='pdf'",
            (draft[0],),
        )
        if int((await cursor.fetchone())[0]):
            await message.reply("⚠️ ഒരു അപേക്ഷയ്ക്ക് ഒരു PDF മാത്രം അനുവദിക്കും. പഴയ PDF മാറ്റാൻ /cancelcomplaint ചെയ്ത് വീണ്ടും തുടങ്ങുക.")
            return
        await db.execute(
            "INSERT INTO complaint_attachments(case_id, source_chat_id, source_message_id, kind, file_name) VALUES(?, ?, ?, 'pdf', ?)",
            (draft[0], message.chat.id, message.message_id, document.file_name or "application.pdf"),
        )
        await db.commit()
    await message.reply("✅ PDF application ലഭിച്ചു. Evidence screenshots ഉണ്ടെങ്കിൽ അയയ്ക്കുക.")


@router.message(F.photo)
async def collect_evidence(message: Message) -> None:
    if message.chat.type != "private" or not message.from_user:
        return
    draft = await _draft(message.from_user.id)
    if not draft:
        return
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT COUNT(*) FROM complaint_attachments WHERE case_id=? AND kind='evidence'",
            (draft[0],),
        )
        count = int((await cursor.fetchone())[0])
        if count >= 3:
            await message.reply("⚠️ പരമാവധി 3 evidence screenshots മാത്രം അനുവദിക്കും.")
            return
        await db.execute(
            "INSERT INTO complaint_attachments(case_id, source_chat_id, source_message_id, kind) VALUES(?, ?, ?, 'evidence')",
            (draft[0], message.chat.id, message.message_id),
        )
        await db.commit()
    await message.reply(f"🖼️ Evidence screenshot ലഭിച്ചു ({count + 1}/3).")


def _action_only_keyboard(case_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚖️ Record action", callback_data=f"complaint:action:{case_id}")]
    ])


@router.message(Command("submitcomplaint"))
async def submit_complaint(message: Message) -> None:
    if message.chat.type != "private" or not message.from_user:
        return
    draft = await _draft(message.from_user.id)
    if not draft:
        await message.answer("📭 Draft അപേക്ഷ ഇല്ല. ആദ്യം /complaint ഉപയോഗിക്കുക.")
        return
    case_id = int(draft[0])
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT source_chat_id, source_message_id, kind, file_name FROM complaint_attachments WHERE case_id=? ORDER BY attachment_id",
            (case_id,),
        )
        attachments = await cursor.fetchall()
    if not any(item[2] == "pdf" for item in attachments):
        await message.answer("⚠️ Submit ചെയ്യുന്നതിന് മുമ്പ് PDF application അയയ്ക്കണം.")
        return
    support_chat_id = int((await _case(case_id))[2])
    # Mark submitted before exposing action buttons so an immediate admin click
    # cannot race the status update after the support message is posted.
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            "UPDATE complaint_cases SET status='submitted', updated_at=CURRENT_TIMESTAMP WHERE case_id=?",
            (case_id,),
        )
        await db.commit()
    try:
        sent = await message.bot.send_message(
            support_chat_id,
            f"📨 <b>NEW APPLICATION / COMPLAINT #{case_id}</b>\n"
            f"Applicant: {html.escape(message.from_user.full_name)}\n"
            f"Telegram ID: <code>{message.from_user.id}</code>\n"
            f"Subject: {html.escape(draft[1])}\n"
            f"Attachments: PDF + {sum(1 for item in attachments if item[2] == 'evidence')} evidence screenshot(s)\n"
            "Review the attached documents and choose an action below.",
            reply_markup=_authority_keyboard(case_id),
        )
        for source_chat_id, source_message_id, kind, file_name in attachments:
            await message.bot.copy_message(
                chat_id=support_chat_id,
                from_chat_id=source_chat_id,
                message_id=source_message_id,
                reply_to_message_id=sent.message_id,
            )
    except Exception:
        async with aiosqlite.connect(database_path) as db:
            await db.execute(
                "UPDATE complaint_cases SET status='delivery_failed', updated_at=CURRENT_TIMESTAMP WHERE case_id=?",
                (case_id,),
            )
            await db.commit()
        await message.answer("⚠️ Support Group-ലേക്ക് പൂർണ്ണമായി അയയ്ക്കാൻ കഴിഞ്ഞില്ല. Support admin-നെ ബന്ധപ്പെടുക; വീണ്ടും submit ചെയ്യുന്നതിന് മുമ്പ് status പരിശോധിക്കണം.")
        return
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            "UPDATE complaint_cases SET status='submitted', updated_at=CURRENT_TIMESTAMP WHERE case_id=?",
            (case_id,),
        )
        await db.commit()
    channel_line = f'\n📢 <a href="{html.escape(support_channel_url, quote=True)}">Support Channel</a>' if support_channel_url else ""
    await message.answer(
        f"✅ അപേക്ഷ <b>#{case_id}</b> വിജയകരമായി സമർപ്പിച്ചു.\n"
        "പരിശോധനയ്ക്ക് ശേഷം status ഇവിടെ അറിയിക്കും."
        f"{channel_line}\n\n/mycomplaints ഉപയോഗിച്ച് status പരിശോധിക്കാം."
    )


@router.callback_query(F.data.startswith("complaint:"))
async def authority_case_action(callback: CallbackQuery) -> None:
    if not callback.message or not callback.data or not callback.from_user:
        await callback.answer()
        return
    parts = callback.data.split(":")
    if len(parts) != 3 or not parts[2].isdigit():
        await callback.answer("Invalid action.", show_alert=True)
        return
    action, case_id = parts[1], int(parts[2])
    case = await _case(case_id)
    if not case or callback.message.chat.id != case[2]:
        await callback.answer("ഈ support group-ൽ case ലഭ്യമല്ല.", show_alert=True)
        return
    if not await _is_support_admin(callback.bot, case[2], callback.from_user.id):
        await callback.answer("Support group admin-മാർക്ക് മാത്രം.", show_alert=True)
        return
    if action == "action":
        await callback.answer("Action രേഖപ്പെടുത്താൻ support group-ൽ /caseaction ID വിശദാംശങ്ങൾ ഉപയോഗിക്കുക.", show_alert=True)
        return
    if action not in {"accept", "reject"}:
        await callback.answer("Invalid action.", show_alert=True)
        return
    if case[4] not in {"submitted", "accepted"}:
        await callback.answer(f"Case status: {case[4]}", show_alert=True)
        return
    status = "accepted" if action == "accept" else "rejected"
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            "UPDATE complaint_cases SET status=?, updated_at=CURRENT_TIMESTAMP WHERE case_id=?",
            (status, case_id),
        )
        await db.commit()
    status_text = "അംഗീകരിച്ചു" if status == "accepted" else "നിരസിച്ചു"
    try:
        await callback.bot.send_message(
            case[1],
            f"📄 നിങ്ങളുടെ അപേക്ഷ #{case_id} {status_text}.\n"
            "കൂടുതൽ വിവരങ്ങൾക്ക് Support Channel / Support Desk ബന്ധപ്പെടുക."
        )
    except Exception:
        pass
    try:
        markup = _action_only_keyboard(case_id) if status == "accepted" else None
        await callback.message.edit_reply_markup(reply_markup=markup)
    except Exception:
        pass
    await callback.answer(f"Case #{case_id}: {status_text}")


@router.message(Command("caseaction"))
async def record_case_action(message: Message) -> None:
    if message.chat.type not in {"group", "supergroup"} or not message.from_user:
        await message.reply("ഈ command support group-ൽ മാത്രം.")
        return
    if not await _is_support_admin(message.bot, message.chat.id, message.from_user.id):
        await message.reply("⛔ Support group admin-മാർക്ക് മാത്രം.")
        return
    args = (message.text or "").split(maxsplit=2)
    if len(args) < 3 or not args[1].isdigit() or not args[2].strip():
        await message.reply("ഉപയോഗം: <code>/caseaction CASE_ID action details</code>")
        return
    case_id, details = int(args[1]), args[2].strip()
    case = await _case(case_id)
    if not case or case[2] != message.chat.id:
        await message.reply("❌ ഈ support group-ൽ case കണ്ടെത്താനായില്ല.")
        return
    if case[4] not in {"submitted", "accepted"}:
        await message.reply(f"ഈ case-ൽ action രേഖപ്പെടുത്താൻ കഴിയില്ല. നിലവിലെ status: {case[4]}")
        return
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            "UPDATE complaint_cases SET status='action_taken', action_details=?, acted_by=?, updated_at=CURRENT_TIMESTAMP WHERE case_id=?",
            (details, message.from_user.id, case_id),
        )
        await db.commit()
    try:
        await message.bot.send_message(
            case[1],
            f"⚖️ നിങ്ങളുടെ അപേക്ഷ #{case_id}-ൽ നടപടി രേഖപ്പെടുത്തിയിട്ടുണ്ട്.\n"
            f"വിവരം: {html.escape(details[:1200])}"
        )
    except Exception:
        await message.reply("⚠️ Action രേഖപ്പെടുത്തി; പക്ഷേ അപേക്ഷകനെ DM ചെയ്യാൻ കഴിഞ്ഞില്ല.")
        return
    await message.reply(f"✅ Case #{case_id}-ൽ നടപടി രേഖപ്പെടുത്തി; അപേക്ഷകനെ അറിയിച്ചു.")


@router.message(Command("mycomplaints"))
async def my_complaints(message: Message) -> None:
    if message.chat.type != "private" or not message.from_user:
        return
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT case_id, subject, status, updated_at FROM complaint_cases WHERE user_id=? AND status!='draft' ORDER BY case_id DESC LIMIT 10",
            (message.from_user.id,),
        )
        rows = await cursor.fetchall()
    if not rows:
        await message.answer("📭 സമർപ്പിച്ച അപേക്ഷകളൊന്നുമില്ല.")
        return
    lines = ["📄 <b>Your applications</b>"]
    for case_id, subject, status, updated_at in rows:
        lines.append(f"#{case_id} — <b>{html.escape(status.upper())}</b> — {html.escape(subject[:100])}")
    await message.answer("\n".join(lines))
