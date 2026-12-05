from __future__ import annotations

import html
import io
import json
import logging
import os
from xml.sax.saxutils import escape

import aiosqlite
from aiogram import F, Router
from aiogram.enums import ChatMemberStatus
from aiogram.filters import Command
from aiogram.types import (
    BufferedInputFile, CallbackQuery, InlineKeyboardButton,
    InlineKeyboardMarkup, Message,
)
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

router = Router(name="complaint_applications")
database_path: str | None = None
support_channel_url: str | None = None
logger = logging.getLogger(__name__)

QUESTIONS = [
    ("applicant_name", "1/8 — നിങ്ങളുടെ പൂർണ്ണ പേര് എന്താണ്?"),
    ("contact", "2/8 — ബന്ധപ്പെടാനുള്ള ഫോൺ നമ്പർ / ഇമെയിൽ നൽകുക. ഇല്ലെങ്കിൽ ‘ഇല്ല’ എന്ന് എഴുതാം."),
    ("address", "3/8 — നിങ്ങളുടെ വിലാസം നൽകുക."),
    ("subject", "4/8 — അപേക്ഷയുടെ വിഷയം / പരാതി എന്തിനെക്കുറിച്ചാണ്?"),
    ("incident_date", "5/8 — സംഭവം നടന്ന തീയതി അറിയാമോ? അറിയില്ലെങ്കിൽ ‘അറിയില്ല’ എന്ന് എഴുതുക."),
    ("details", "6/8 — സംഭവത്തിന്റെ മുഴുവൻ വിവരങ്ങളും ക്രമത്തിൽ വിശദീകരിക്കുക."),
    ("requested_action", "7/8 — നിങ്ങൾ പ്രതീക്ഷിക്കുന്ന നടപടി എന്താണ്?"),
    ("declaration", "8/8 — നൽകിയ വിവരങ്ങൾ ശരിയാണെന്നും പരിശോധിക്കാൻ സമർപ്പിക്കുന്നതാണെന്നും സ്ഥിരീകരിക്കുന്നുണ്ടോ? ‘അതെ’ എന്ന് എഴുതുക."),
]
ANONYMOUS_QUESTIONS = [
    ("incident_location", "1/6 — സംഭവം നടന്ന സ്ഥലം / പ്രദേശം (വ്യക്തിഗത വിലാസം വേണ്ട; അറിയില്ലെങ്കിൽ അറിയില്ല എന്ന് എഴുതുക)."),
    ("subject", "2/6 — പരാതിയുടെ വിഷയം എന്താണ്?"),
    ("incident_date", "3/6 — സംഭവം നടന്ന തീയതി അറിയാമോ? അറിയില്ലെങ്കിൽ ‘അറിയില്ല’ എന്ന് എഴുതുക."),
    ("details", "4/6 — സംഭവത്തിന്റെ മുഴുവൻ വിവരങ്ങളും ക്രമത്തിൽ വിശദീകരിക്കുക. പേരുകൾ/ഫോൺ നമ്പറുകൾ ആവശ്യമില്ലെങ്കിൽ ഉൾപ്പെടുത്തരുത്."),
    ("requested_action", "5/6 — നിങ്ങൾ പ്രതീക്ഷിക്കുന്ന നടപടി എന്താണ്?"),
    ("declaration", "6/6 — നൽകിയ വിവരങ്ങൾ ശരിയാണെന്നും anonymous ആയി സമർപ്പിക്കണമെന്നും സ്ഥിരീകരിക്കുന്നുണ്ടോ? ‘അതെ’ എന്ന് എഴുതുക."),
]


def _questions(is_anonymous: bool):
    return ANONYMOUS_QUESTIONS if is_anonymous else QUESTIONS


def _mode_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🛡️ Anonymous Report", callback_data="complaint:mode:anonymous")],
        [InlineKeyboardButton(text="👤 Normal Report", callback_data="complaint:mode:named")],
    ])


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
            "SELECT case_id, subject, status, is_anonymous FROM complaint_cases WHERE user_id=? AND status='draft' ORDER BY case_id DESC LIMIT 1",
            (user_id,),
        )
        return await cursor.fetchone()


async def _case(case_id: int):
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT case_id, user_id, support_chat_id, subject, status, is_anonymous FROM complaint_cases WHERE case_id=?",
            (case_id,),
        )
        return await cursor.fetchone()


async def _answers(case_id: int) -> dict[str, str]:
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT field_key, answer FROM complaint_responses WHERE case_id=?",
            (case_id,),
        )
        return {key: value for key, value in await cursor.fetchall()}


async def _attachments(case_id: int):
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT source_chat_id, source_message_id, kind, file_name FROM complaint_attachments WHERE case_id=? ORDER BY attachment_id",
            (case_id,),
        )
        return await cursor.fetchall()


def _authority_keyboard(case_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Accept", callback_data=f"complaint:accept:{case_id}"),
            InlineKeyboardButton(text="❌ Reject", callback_data=f"complaint:reject:{case_id}"),
        ],
        [InlineKeyboardButton(text="⚖️ Record action", callback_data=f"complaint:action:{case_id}")],
    ])


def _verification_keyboard(case_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Verify & Submit", callback_data=f"complaint:verify:{case_id}")],
        [InlineKeyboardButton(text="✏️ Edit / Restart answers", callback_data=f"complaint:edit:{case_id}")],
    ])


def _make_pdf(case_id: int, answers: dict[str, str], is_anonymous: bool = False) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, rightMargin=48, leftMargin=48,
        topMargin=48, bottomMargin=48, title=f"GARUDA Application #{case_id}",
    )
    styles = getSampleStyleSheet()
    body_font = "Helvetica"
    # Use an installed Unicode font when available; this keeps Malayalam text
    # selectable and readable on deployments that include a Malayalam font.
    font_candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansMalayalam-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansMalayalam[wght].ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for font_path in font_candidates:
        if os.path.exists(font_path):
            try:
                pdfmetrics.registerFont(TTFont("GarudaUnicode", font_path))
                body_font = "GarudaUnicode"
                break
            except Exception:
                logger.warning("Could not register PDF font %s", font_path, exc_info=True)
    title_style = ParagraphStyle(
        "GarudaTitle", parent=styles["Title"], fontName=body_font,
        fontSize=16, leading=21, textColor=colors.HexColor("#17365D"),
    )
    label_style = ParagraphStyle(
        "GarudaLabel", parent=styles["Heading4"], fontName=body_font,
        fontSize=10, leading=14, spaceAfter=3,
    )
    value_style = ParagraphStyle(
        "GarudaValue", parent=styles["BodyText"], fontName=body_font,
        fontSize=10, leading=15, alignment=TA_LEFT, wordWrap="CJK",
    )
    story = [
        Paragraph("GARUDA — APPLICATION / COMPLAINT", title_style),
        Paragraph(f"Application reference: #{case_id}", label_style),
        Spacer(1, 12),
    ]
    labels = {
        "applicant_name": "Applicant full name",
        "contact": "Contact details",
        "address": "Address",
        "incident_location": "Incident location (non-identifying)",
        "subject": "Subject",
        "incident_date": "Incident date",
        "details": "Description of the incident / application",
        "requested_action": "Requested action",
        "declaration": "Applicant declaration",
    }
    questions = _questions(is_anonymous)
    if is_anonymous:
        story.append(Paragraph("Applicant identity: ANONYMOUS", label_style))
        story.append(Paragraph("The applicant identity and Telegram account details are withheld from the reviewing group.", value_style))
        story.append(Spacer(1, 8))
    for key, prompt in questions:
        value = answers.get(key, "")
        story.append(Paragraph(escape(labels[key]), label_style))
        story.append(Paragraph(escape(value).replace("\n", "<br/>"), value_style))
        story.append(Spacer(1, 8))
    story.append(Spacer(1, 12))
    story.append(Paragraph(
        "Generated by GARUDA from information supplied by the applicant. "
        "The applicant must review this document before submission.",
        styles["Italic"],
    ))
    doc.build(story)
    return buffer.getvalue()


@router.message(Command("complaint"))
async def start_complaint(message: Message) -> None:
    if message.chat.type != "private" or not message.from_user:
        await message.reply("📄 അപേക്ഷ GARUDA-യുടെ private DM-ൽ മാത്രം ആരംഭിക്കാം.")
        return
    support_chat_id = await _support_group_id()
    if support_chat_id is None:
        await message.answer("⚠️ Support group configure ചെയ്തിട്ടില്ല. പിന്നീട് വീണ്ടും ശ്രമിക്കുക.")
        return
    existing = await _draft(message.from_user.id)
    if existing:
        questions = _questions(bool(existing[3]))
        answers = await _answers(int(existing[0]))
        next_prompt = next((prompt for key, prompt in questions if key not in answers), None)
        if next_prompt:
            await message.answer(f"📝 Draft അപേക്ഷ #{existing[0]} തുടരാം.\n{next_prompt}")
        else:
            await message.answer(f"📝 Draft അപേക്ഷ #{existing[0]} തയ്യാറാണ്. /previewcomplaint ഉപയോഗിക്കുക.")
        return
    await message.answer(
        "📄 <b>ഏത് രീതിയിൽ പരാതി നൽകണം?</b>\n\n"
        "Anonymous Report തിരഞ്ഞെടുക്കുമ്പോൾ Support Group-ൽ നിങ്ങളുടെ പേര്, Telegram ID, ഫോൺ നമ്പർ, വിലാസം എന്നിവ കാണിക്കില്ല.\n"
        "ബോട്ടിന് മാത്രം status അറിയിക്കാനായി നിങ്ങളുടെ Telegram account തിരിച്ചറിയാൻ കഴിയും.\n\n"
        "Evidence അയയ്ക്കുമ്പോൾ മുഖം, username, phone number, മറ്റ് തിരിച്ചറിയൽ വിവരങ്ങൾ മറച്ചിടുക.",
        reply_markup=_mode_keyboard(),
    )


@router.callback_query(F.data.startswith("complaint:mode:"))
async def choose_complaint_mode(callback: CallbackQuery) -> None:
    if not callback.message or callback.message.chat.type != "private" or not callback.from_user:
        await callback.answer("Private DM-ൽ മാത്രം.", show_alert=True)
        return
    mode = callback.data.rsplit(":", 1)[-1]
    if mode not in {"anonymous", "named"}:
        await callback.answer("Invalid choice.", show_alert=True)
        return
    existing = await _draft(callback.from_user.id)
    if existing:
        await callback.answer("നിലവിലുള്ള draft തുടരുക.", show_alert=True)
        return
    support_chat_id = await _support_group_id()
    if support_chat_id is None:
        await callback.answer("Support group configure ചെയ്തിട്ടില്ല.", show_alert=True)
        return
    is_anonymous = 1 if mode == "anonymous" else 0
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "INSERT INTO complaint_cases(user_id, support_chat_id, subject, status, is_anonymous) VALUES(?, ?, 'Application / Complaint', 'draft', ?)",
            (callback.from_user.id, support_chat_id, is_anonymous),
        )
        case_id = int(cursor.lastrowid)
        await db.commit()
    questions = _questions(bool(is_anonymous))
    privacy_note = "\n\n🛡️ Anonymous mode: നിങ്ങളുടെ identity Support Group-ൽ പങ്കിടില്ല." if is_anonymous else ""
    await callback.message.answer(
        f"📄 <b>അപേക്ഷ #{case_id} ആരംഭിച്ചു</b>{privacy_note}\n\n"
        "ഓരോ ചോദ്യത്തിനും പ്രത്യേകം മറുപടി നൽകുക. PDF നിങ്ങൾക്ക് പരിശോധനയ്ക്ക് ലഭിക്കും; സ്ഥിരീകരിച്ചാൽ മാത്രമേ Support Group-ലേക്ക് അയയ്ക്കൂ.\n"
        "/cancelcomplaint ഉപയോഗിച്ച് നിർത്താം.\n\n" + questions[0][1]
    )
    await callback.answer("Application mode selected.")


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
        await db.execute("DELETE FROM complaint_responses WHERE case_id=?", (draft[0],))
        await db.execute(
            "DELETE FROM complaint_cases WHERE case_id=? AND user_id=? AND status='draft'",
            (draft[0], message.from_user.id),
        )
        await db.commit()
    await message.answer("🗑️ Draft അപേക്ഷ cancel ചെയ്തു.")


@router.message(Command("editcomplaint"))
async def edit_complaint(message: Message) -> None:
    if message.chat.type != "private" or not message.from_user:
        return
    draft = await _draft(message.from_user.id)
    if not draft:
        await message.answer("📭 തിരുത്താനുള്ള draft ഇല്ല. /complaint ഉപയോഗിച്ച് പുതിയത് ആരംഭിക്കുക.")
        return
    async with aiosqlite.connect(database_path) as db:
        await db.execute("DELETE FROM complaint_responses WHERE case_id=?", (draft[0],))
        await db.execute("DELETE FROM complaint_attachments WHERE case_id=? AND kind='pdf'", (draft[0],))
        await db.commit()
    case = await _case(int(draft[0]))
    await message.answer("✏️ ഉത്തരങ്ങൾ വീണ്ടും നൽകാം. Evidence ചിത്രങ്ങൾ നിലനിർത്തിയിട്ടുണ്ട്.\n" + _questions(bool(case[5]))[0][1])


@router.message(Command("previewcomplaint"))
async def preview_complaint(message: Message) -> None:
    if message.chat.type != "private" or not message.from_user:
        return
    draft = await _draft(message.from_user.id)
    if not draft:
        await message.answer("📭 Draft അപേക്ഷയില്ല. ആദ്യം /complaint ഉപയോഗിക്കുക.")
        return
    case_id = int(draft[0])
    answers = await _answers(case_id)
    case = await _case(case_id)
    questions = _questions(bool(case[5]))
    missing = next(((key, prompt) for key, prompt in questions if key not in answers), None)
    if missing:
        await message.answer("⚠️ എല്ലാ ചോദ്യങ്ങൾക്കും മറുപടി നൽകണം.\n" + missing[1])
        return
    pdf_bytes = _make_pdf(case_id, answers, bool(case[5]))
    sent = await message.answer_document(
        BufferedInputFile(pdf_bytes, filename=f"GARUDA_Application_{case_id}.pdf"),
        caption=(
            f"📄 <b>അപേക്ഷ #{case_id} — പരിശോധനയ്ക്കുള്ള PDF</b>\n"
            "PDF തുറന്ന് എല്ലാ വിവരങ്ങളും ശരിയാണെന്ന് ഉറപ്പാക്കുക. "
            "തിരുത്തണമെങ്കിൽ Edit / Restart answers അമർത്തുക. ശരിയെങ്കിൽ Verify & Submit അമർത്തുക."
        ),
        reply_markup=_verification_keyboard(case_id),
    )
    async with aiosqlite.connect(database_path) as db:
        await db.execute("DELETE FROM complaint_attachments WHERE case_id=? AND kind='pdf'", (case_id,))
        await db.execute(
            "INSERT INTO complaint_attachments(case_id, source_chat_id, source_message_id, kind, file_name) "
            "VALUES(?, ?, ?, 'pdf', ?)",
            (case_id, message.chat.id, sent.message_id, f"GARUDA_Application_{case_id}.pdf"),
        )
        await db.commit()


@router.message(F.text)
async def collect_answer(message: Message) -> None:
    if message.chat.type != "private" or not message.from_user or not message.text:
        return
    if message.text.startswith("/"):
        return
    draft = await _draft(message.from_user.id)
    if not draft:
        return
    case_id = int(draft[0])
    case = await _case(case_id)
    questions = _questions(bool(case[5]))
    answers = await _answers(case_id)
    next_item = next(((key, prompt) for key, prompt in questions if key not in answers), None)
    if not next_item:
        await message.answer("എല്ലാ ചോദ്യങ്ങൾക്കും മറുപടി ലഭിച്ചു. തെളിവുകൾ ചേർക്കാം; ശേഷം /previewcomplaint ഉപയോഗിക്കുക.")
        return
    key, _ = next_item
    value = message.text.strip()
    if len(value) < 1 or len(value) > 5000:
        await message.answer("⚠️ മറുപടി 1 മുതൽ 5000 അക്ഷരങ്ങൾക്കുള്ളിൽ നൽകുക.")
        return
    if key == "declaration" and value.casefold() not in {"അതെ", "yes", "ஆம்", "हाँ", "അതെ, ശരിയാണ്"}:
        await message.answer("അപേക്ഷ സ്ഥിരീകരിക്കാൻ ‘അതെ’ എന്ന് മറുപടി നൽകുക.")
        return
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            "INSERT OR REPLACE INTO complaint_responses(case_id, field_key, answer) VALUES(?, ?, ?)",
            (case_id, key, value),
        )
        if key == "subject":
            await db.execute(
                "UPDATE complaint_cases SET subject=?, updated_at=CURRENT_TIMESTAMP WHERE case_id=?",
                (value[:180], case_id),
            )
        await db.commit()
    answers[key] = value
    next_prompt = next((prompt for next_key, prompt in questions if next_key not in answers), None)
    if next_prompt:
        await message.answer("✅ മറുപടി രേഖപ്പെടുത്തി.\n\n" + next_prompt)
    else:
        await message.answer(
            "✅ എല്ലാ വിവരങ്ങളും ലഭിച്ചു. ആവശ്യമെങ്കിൽ പരമാവധി 3 evidence screenshots photo ആയി അയയ്ക്കുക. "
            "ശേഷം /previewcomplaint അയച്ച് PDF പരിശോധിക്കുക. Evidence വേണ്ടെങ്കിൽ നേരിട്ട് preview ചെയ്യാം."
        )


@router.message(F.photo)
async def collect_evidence(message: Message) -> None:
    if message.chat.type != "private" or not message.from_user:
        return
    draft = await _draft(message.from_user.id)
    if not draft:
        return
    case = await _case(int(draft[0]))
    questions = _questions(bool(case[5]))
    answers = await _answers(int(draft[0]))
    if len(answers) != len(questions):
        await message.reply("⚠️ ആദ്യം ബോട്ടിന്റെ എല്ലാ ചോദ്യങ്ങൾക്കും മറുപടി നൽകുക.")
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
    await message.reply(f"🖼️ Evidence screenshot ലഭിച്ചു ({count + 1}/3). /previewcomplaint ഉപയോഗിച്ച് PDF തയ്യാറാക്കാം.")


async def _submit_case(bot, case_id: int, applicant_id: int, applicant_name: str) -> tuple[bool, str]:
    case = await _case(case_id)
    if not case or case[1] != applicant_id or case[4] != "draft":
        return False, "ഈ അപേക്ഷ submit ചെയ്യാൻ കഴിയില്ല. Status പരിശോധിക്കുക."
    answers = await _answers(case_id)
    is_anonymous = bool(case[5])
    questions = _questions(is_anonymous)
    if len(answers) != len(questions):
        return False, "അപേക്ഷയിലെ എല്ലാ ചോദ്യങ്ങൾക്കും മറുപടി നൽകിയിട്ടില്ല."
    attachments = await _attachments(case_id)
    if not any(item[2] == "pdf" for item in attachments):
        return False, "ആദ്യം /previewcomplaint ഉപയോഗിച്ച് PDF തയ്യാറാക്കി പരിശോധിക്കുക."
    support_chat_id = int(case[2])
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            "UPDATE complaint_cases SET status='submitted', updated_at=CURRENT_TIMESTAMP WHERE case_id=? AND status='draft'",
            (case_id,),
        )
        await db.commit()
    try:
        sent = await bot.send_message(
            support_chat_id,
            f"📨 <b>NEW APPLICATION / COMPLAINT #{case_id}</b>\n"
            + ("🛡️ <b>Anonymous report</b> — applicant identity withheld\n" if is_anonymous else f"Applicant: {html.escape(applicant_name)}\nTelegram ID: <code>{applicant_id}</code>\n")
            + f"Subject: {html.escape(case[3])}\n"
            f"Evidence: {sum(1 for item in attachments if item[2] == 'evidence')} screenshot(s)\n"
            "Applicant reviewed and confirmed the generated PDF. Review the attached documents and choose an action below.",
            reply_markup=_authority_keyboard(case_id),
        )
        for source_chat_id, source_message_id, kind, file_name in attachments:
            await bot.copy_message(
                chat_id=support_chat_id, from_chat_id=source_chat_id,
                message_id=source_message_id, reply_to_message_id=sent.message_id,
            )
    except Exception:
        async with aiosqlite.connect(database_path) as db:
            await db.execute(
                "UPDATE complaint_cases SET status='delivery_failed', updated_at=CURRENT_TIMESTAMP WHERE case_id=?",
                (case_id,),
            )
            await db.commit()
        logger.exception("Could not deliver complaint case %s to support group", case_id)
        return False, "Support Group-ലേക്ക് അയയ്ക്കാൻ കഴിഞ്ഞില്ല. Support admin-നെ ബന്ധപ്പെടുക."
    return True, "അപേക്ഷ വിജയകരമായി സമർപ്പിച്ചു."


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
    if action in {"verify", "edit"}:
        if not case or case[1] != callback.from_user.id or case[4] != "draft" or callback.message.chat.type != "private":
            await callback.answer("ഈ അപേക്ഷ നിങ്ങൾക്ക് സ്ഥിരീകരിക്കാനാവില്ല.", show_alert=True)
            return
        if action == "edit":
            async with aiosqlite.connect(database_path) as db:
                await db.execute("DELETE FROM complaint_responses WHERE case_id=?", (case_id,))
                await db.execute("DELETE FROM complaint_attachments WHERE case_id=? AND kind='pdf'", (case_id,))
                await db.commit()
            await callback.message.answer("✏️ ഉത്തരങ്ങൾ വീണ്ടും നൽകാം. Evidence ചിത്രങ്ങൾ നിലനിർത്തിയിട്ടുണ്ട്.\n" + _questions(bool(case[5]))[0][1])
            await callback.answer("Edit mode ആരംഭിച്ചു.")
            return
        ok, result = await _submit_case(callback.bot, case_id, callback.from_user.id, callback.from_user.full_name)
        await callback.answer("Submitted" if ok else result[:180], show_alert=not ok)
        if ok:
            channel_line = f'\n📢 <a href="{html.escape(support_channel_url, quote=True)}">Support Channel</a>' if support_channel_url else ""
            await callback.message.answer(
                f"✅ അപേക്ഷ <b>#{case_id}</b> വിജയകരമായി സമർപ്പിച്ചു.\n"
                "പരിശോധനയ്ക്ക് ശേഷം status ഇവിടെ അറിയിക്കും."
                f"{channel_line}\n\n/mycomplaints ഉപയോഗിച്ച് status പരിശോധിക്കാം."
            )
            try:
                await callback.message.edit_reply_markup(reply_markup=None)
            except Exception:
                pass
        return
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
            case[1], f"📄 നിങ്ങളുടെ അപേക്ഷ #{case_id} {status_text}.\n"
            "കൂടുതൽ വിവരങ്ങൾക്ക് Support Channel / Support Desk ബന്ധപ്പെടുക."
        )
    except Exception:
        pass
    try:
        markup = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⚖️ Record action", callback_data=f"complaint:action:{case_id}")]
        ]) if status == "accepted" else None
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
            case[1], f"⚖️ നിങ്ങളുടെ അപേക്ഷ #{case_id}-ൽ നടപടി രേഖപ്പെടുത്തിയിട്ടുണ്ട്.\n"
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
