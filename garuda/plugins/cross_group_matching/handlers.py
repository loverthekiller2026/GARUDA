from __future__ import annotations

import html
import logging
import re

import aiosqlite
from aiogram import F, Router
from aiogram.dispatcher.event.bases import UNHANDLED
from aiogram.enums import ChatMemberStatus, ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import Message

from ...config import Settings

router = Router(name="cross_group_member_matching")
database_path: str | None = None
logger = logging.getLogger(__name__)

_PUBLIC_TME = re.compile(r"^(?:https?://)?(?:www\.)?t\.me/([A-Za-z][A-Za-z0-9_]{4,})/?$")


def parse_public_group_reference(value: str) -> str | None:
    """Return an @username for a public t.me link; private invite links are unsupported."""
    value = value.strip()
    if value.startswith("@") and re.fullmatch(r"@[A-Za-z][A-Za-z0-9_]{4,}", value):
        return value
    match = _PUBLIC_TME.fullmatch(value)
    return f"@{match.group(1)}" if match else None


async def _is_group_admin(message: Message) -> bool:
    if not message.from_user or message.chat.type not in {ChatType.GROUP, ChatType.SUPERGROUP}:
        return False
    try:
        member = await message.bot.get_chat_member(message.chat.id, message.from_user.id)
    except TelegramAPIError:
        return False
    return member.status in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}


async def _set_tracking(chat_id: int, enabled: bool) -> None:
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            "INSERT INTO plugin_settings(chat_id, plugin, setting, value) "
            "VALUES(?, 'cross_group_matching', 'tracking_enabled', ?) "
            "ON CONFLICT(chat_id, plugin, setting) DO UPDATE SET value=excluded.value",
            (chat_id, "true" if enabled else "false"),
        )
        if not enabled:
            await db.execute("DELETE FROM crossmatch_members WHERE chat_id=?", (chat_id,))
        await db.commit()


async def _send_report_chunks(bot, chat_id: int, report: str) -> None:
    chunk = ""
    for line in report.splitlines():
        candidate = f"{chunk}\n{line}" if chunk else line
        if len(candidate) > 3800 and chunk:
            await bot.send_message(chat_id, chunk, disable_web_page_preview=True)
            chunk = line
        else:
            chunk = candidate
    if chunk:
        await bot.send_message(chat_id, chunk, disable_web_page_preview=True)


async def _tracking_enabled(chat_id: int) -> bool:
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT value FROM plugin_settings WHERE chat_id=? "
            "AND plugin='cross_group_matching' AND setting='tracking_enabled'",
            (chat_id,),
        )
        row = await cursor.fetchone()
    return bool(row and row[0] == "true")


@router.message(Command("crossmatch"))
async def crossmatch_command(message: Message) -> None:
    settings = Settings()
    argument = (message.text or "").partition(" ")[2].strip()

    # Group admins explicitly opt their own group in/out of lightweight member-ID tracking.
    if message.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}:
        if not await _is_group_admin(message):
            await message.reply("⛔ Group admins-ന് മാത്രം tracking enable/disable ചെയ്യാം.")
            return
        mode = argument.lower()
        if mode == "tracking on":
            await _set_tracking(message.chat.id, True)
            await message.reply(
                "✅ Cross-Group Matching tracking ON. ഇനി മുതൽ group-ൽ message അയക്കുന്ന "
                "members-ന്റെ ID, പേര്, username മാത്രം സൂക്ഷിക്കും; message content സൂക്ഷിക്കില്ല."
            )
        elif mode == "tracking off":
            await _set_tracking(message.chat.id, False)
            await message.reply("🔕 Tracking OFF. ഈ group-ൽ നിന്നുള്ള stored member records നീക്കി.")
        else:
            await message.reply(
                "ഉപയോഗം: <code>/crossmatch tracking on</code> അല്ലെങ്കിൽ "
                "<code>/crossmatch tracking off</code>"
            )
        return

    # Matching itself is private-chat-only and restricted to the configured bot owner.
    if message.chat.type != ChatType.PRIVATE:
        return
    if not message.from_user or settings.bot_owner_id != message.from_user.id:
        await message.reply("⛔ ഈ matching command configured Bot Owner-ന് മാത്രം.")
        return
    if not argument:
        await message.reply(
            "ഉപയോഗം: <code>/crossmatch https://t.me/public_group</code>\n"
            "Private invite links scan ചെയ്യാൻ Telegram Bot API അനുവദിക്കുന്നില്ല. "
            "Target group-ലും home group-ലും tracking ON ആയിരിക്കണം."
        )
        return
    if not database_path or not settings.crossmatch_home_group_id:
        await message.reply("❌ CROSSMATCH_HOME_GROUP_ID / database configuration missing.")
        return
    if not settings.log_group_id:
        await message.reply("❌ LOG_GROUP_ID configure ചെയ്തിട്ടില്ല. Match report അയക്കാൻ കഴിയില്ല.")
        return

    reference = parse_public_group_reference(argument)
    if not reference:
        await message.reply(
            "❌ Public group link അല്ലെങ്കിൽ @username നൽകുക. Private invite link, "
            "t.me/c link എന്നിവ Bot API വഴി resolve ചെയ്യാൻ കഴിയില്ല."
        )
        return

    try:
        target = await message.bot.get_chat(reference)
        if target.type not in {ChatType.GROUP, ChatType.SUPERGROUP}:
            await message.reply("❌ നൽകിയ link ഒരു Telegram group-ലേക്ക് പോകുന്നില്ല.")
            return
        home_id = settings.crossmatch_home_group_id
        if target.id == home_id:
            await message.reply("❌ Target group, configured home group തന്നെയാണ്.")
            return

        me = await message.bot.get_me()
        for chat_id in (home_id, target.id):
            bot_member = await message.bot.get_chat_member(chat_id, me.id)
            if bot_member.status in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}:
                await message.reply("❌ GARUDA home group-ലും target group-ലും അംഗമായിരിക്കണം.")
                return

        if not await _tracking_enabled(home_id) or not await _tracking_enabled(target.id):
            await message.reply(
                "❌ രണ്ട് ഗ്രൂപ്പുകളിലും admin <code>/crossmatch tracking on</code> enable ചെയ്യണം."
            )
            return

        async with aiosqlite.connect(database_path) as db:
            cursor = await db.execute(
                "SELECT a.user_id, a.first_name, a.last_name, a.username "
                "FROM crossmatch_members a INNER JOIN crossmatch_members b "
                "ON a.user_id=b.user_id WHERE a.chat_id=? AND b.chat_id=? "
                "ORDER BY a.first_name COLLATE NOCASE, a.last_name COLLATE NOCASE",
                (home_id, target.id),
            )
            matches = await cursor.fetchall()
            cursor = await db.execute(
                "SELECT COUNT(*) FROM crossmatch_members WHERE chat_id=?", (home_id,)
            )
            home_seen = int((await cursor.fetchone())[0])
            cursor = await db.execute(
                "SELECT COUNT(*) FROM crossmatch_members WHERE chat_id=?", (target.id,)
            )
            target_seen = int((await cursor.fetchone())[0])

        title = html.escape(target.title or str(target.id))
        lines = [
            "🔎 <b>GARUDA Cross-Group Member Matching</b>",
            f"Target: <b>{title}</b>",
            f"Home group tracked members: <b>{home_seen}</b>",
            f"Target group tracked members: <b>{target_seen}</b>",
            f"Common observed members: <b>{len(matches)}</b>",
            "",
        ]
        for index, (user_id, first, last, username) in enumerate(matches, 1):
            name = html.escape(" ".join(part for part in (first, last) if part) or "Unknown")
            identity = f'<a href="tg://user?id={int(user_id)}">{name}</a>'
            if username:
                identity += f" (@{html.escape(username)})"
            lines.append(f"{index}. {identity} — <code>{int(user_id)}</code>")
        if not matches:
            lines.append("No common observed members found.")
        lines.append(
            "\n<i>Report is based only on users whose messages GARUDA observed after "
            "tracking was enabled. It is not a complete Telegram member-list scan.</i>"
        )
        report = "\n".join(lines)
        await _send_report_chunks(message.bot, settings.log_group_id, report)
        await message.reply(
            f"✅ Matching complete. <b>{len(matches)}</b> common observed members found. "
            "Detailed report log group-ലേക്ക് അയച്ചു."
        )
    except TelegramAPIError as exc:
        logger.warning("Cross-group match failed for owner request: %s", exc)
        await message.reply(
            "❌ Target group access/lookup പരാജയപ്പെട്ടു. Public username ശരിയാണോ, "
            "GARUDA രണ്ട് ഗ്രൂപ്പുകളിലും അംഗമാണോ എന്ന് പരിശോധിക്കുക."
        )


@router.message(F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def track_observed_group_members(message: Message):
    if (
        not database_path
        or not message.from_user
        or message.from_user.is_bot
        or (message.text or "").lstrip().startswith("/")
        or not await _tracking_enabled(message.chat.id)
    ):
        return UNHANDLED
    user = message.from_user
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            "INSERT INTO crossmatch_members(chat_id, user_id, first_name, last_name, username, last_seen_at) "
            "VALUES(?, ?, ?, ?, ?, CURRENT_TIMESTAMP) "
            "ON CONFLICT(chat_id, user_id) DO UPDATE SET "
            "first_name=excluded.first_name, last_name=excluded.last_name, "
            "username=excluded.username, last_seen_at=CURRENT_TIMESTAMP",
            (message.chat.id, user.id, user.first_name or "", user.last_name or "", user.username or ""),
        )
        await db.commit()
    return UNHANDLED
