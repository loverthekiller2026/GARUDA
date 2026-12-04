from __future__ import annotations

import logging
from io import BytesIO

import aiosqlite
from aiogram import Router
from aiogram.enums import ChatMemberStatus
from aiogram.filters import Command
from aiogram.types import ChatJoinRequest, Message

from .service import ProfileImageModerator, contains_adult_text, looks_obviously_fake_name

router = Router(name="join_safety")
log = logging.getLogger(__name__)
database_path: str | None = None
image_moderator: ProfileImageModerator | None = None

PRIVACY_WARNING = (
    "🛡️ <b>GARUDA Profile Privacy Notice</b>\n\n"
    "Your profile photo appears to contain a visible human face. Profile photos, "
    "usernames and phone numbers can be copied or misused by scammers on social "
    "platforms. To protect your privacy, please consider using a non-identifying "
    "image and avoid sharing your phone number or personal details with strangers.\n\n"
    "This is a precautionary notice, not an accusation. You may keep your photo if you wish."
)


async def _is_group_admin(message: Message) -> bool:
    if not message.from_user or message.chat.type not in {"group", "supergroup"}:
        return False
    try:
        member = await message.bot.get_chat_member(message.chat.id, message.from_user.id)
    except Exception:
        return False
    return member.status in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}


async def _enabled(chat_id: int) -> bool:
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute("SELECT enabled FROM join_safety_settings WHERE chat_id=?", (chat_id,))
        row = await cursor.fetchone()
    return bool(row and row[0] == 1)


@router.message(Command("joinsafety"))
async def joinsafety_command(message: Message) -> None:
    if message.chat.type not in {"group", "supergroup"}:
        await message.reply("ഈ command group-ൽ മാത്രം ഉപയോഗിക്കാം.")
        return
    if not await _is_group_admin(message):
        await message.reply("⛔ Group admin-മാർക്ക് മാത്രം.")
        return
    args = (message.text or "").split(maxsplit=1)
    mode = args[1].strip().lower() if len(args) > 1 else "status"
    if mode not in {"on", "off", "status"}:
        await message.reply("ഉപയോഗം: <code>/joinsafety on</code>, <code>/joinsafety off</code>, <code>/joinsafety status</code>")
        return
    if mode != "status":
        async with aiosqlite.connect(database_path) as db:
            await db.execute(
                "INSERT INTO join_safety_settings(chat_id, enabled, updated_by) VALUES(?, ?, ?) "
                "ON CONFLICT(chat_id) DO UPDATE SET enabled=excluded.enabled, updated_by=excluded.updated_by, updated_at=CURRENT_TIMESTAMP",
                (message.chat.id, 1 if mode == "on" else 0, message.from_user.id),
            )
            await db.commit()
        await message.reply(f"🛡️ Join Safety <b>{mode.upper()}</b> ആയി.")
        return
    enabled = await _enabled(message.chat.id)
    vision = "configured" if image_moderator and image_moderator.configured else "not configured (text checks only)"
    await message.reply(
        f"🛡️ <b>Join Safety: {'ON' if enabled else 'OFF'}</b>\n"
        f"Profile image screening: <b>{vision}</b>\n"
        "Commands: <code>/joinsafety on|off|status</code>"
    )


async def _get_profile_image(bot, user_id: int) -> bytes | None:
    photos = await bot.get_user_profile_photos(user_id=user_id, limit=1)
    if not photos.total_count or not photos.photos:
        return None
    photo = photos.photos[0][-1]
    file = await bot.get_file(photo.file_id)
    if not file.file_path:
        return None
    buffer = BytesIO()
    await bot.download_file(file.file_path, destination=buffer)
    return buffer.getvalue()


@router.chat_join_request()
async def screen_join_request(request: ChatJoinRequest) -> None:
    if not database_path or not await _enabled(request.chat.id):
        return

    user = request.from_user
    name = " ".join(part for part in (user.first_name, user.last_name) if part)
    username = user.username or ""
    reject_reason = None
    if contains_adult_text(name, username):
        reject_reason = "Profile name or username contains adult/explicit terms."
    elif looks_obviously_fake_name(user.first_name, user.last_name):
        reject_reason = "Profile name is blank or appears machine-generated."

    assessment = None
    try:
        image_bytes = await _get_profile_image(request.bot, user.id)
        if image_bytes and image_moderator:
            assessment = await image_moderator.assess(image_bytes)
            if assessment.available and assessment.adult_content:
                reject_reason = "Profile photo appears to contain explicit sexual content."
    except Exception:
        log.exception("Could not inspect profile photo for join request user_id=%s", user.id)

    if reject_reason:
        try:
            # The temporary user_chat_id is valid while the request is pending.
            try:
                await request.bot.send_message(
                    request.user_chat_id,
                    "Your join request was declined by the group's profile-safety rules. "
                    "Please review your profile name, username and photo, then submit a new request if appropriate.",
                )
            except Exception:
                pass
            await request.decline()
            log.info("Join request declined: chat_id=%s user_id=%s reason=%s", request.chat.id, user.id, reject_reason)
        except Exception:
            log.exception("Failed to decline join request chat_id=%s user_id=%s", request.chat.id, user.id)
        return

    # Telegram's temporary user_chat_id is guaranteed only while the request is
    # pending. Send the advisory immediately before approval so delivery is possible.
    # Face presence is only a privacy cue; it does NOT prove a photo is original.
    if assessment and assessment.available and assessment.human_face_present:
        try:
            await request.bot.send_message(request.user_chat_id, PRIVACY_WARNING)
        except Exception:
            log.info("Could not deliver profile privacy notice to user_id=%s", user.id)

    try:
        await request.approve()
        log.info("Join request approved: chat_id=%s user_id=%s", request.chat.id, user.id)
    except Exception:
        log.exception("Failed to approve join request chat_id=%s user_id=%s", request.chat.id, user.id)
        return
