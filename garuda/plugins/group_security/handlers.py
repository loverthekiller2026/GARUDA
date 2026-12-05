from __future__ import annotations

import asyncio
import html
import json
import logging
import time
from datetime import datetime, timedelta, timezone

import aiosqlite
from aiogram import F, Router
from aiogram.dispatcher.event.bases import UNHANDLED
from aiogram.enums import ChatMemberStatus
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery,
    ChatMemberUpdated,
    ChatPermissions,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from ..management.permissions import is_power_user, is_sudo_user, require_moderation_access
from .service import (
    CAPTCHA_MAX_ATTEMPTS,
    CAPTCHA_TTL_SECONDS,
    FLOOD_MUTE_SECONDS,
    RAID_LOCK_SECONDS,
    RAID_WINDOW_SECONDS,
    should_trigger_flood,
    should_trigger_raid,
    create_captcha,
    captcha_question,
)

router = Router(name="group_security")
database_path: str | None = None
log = logging.getLogger(__name__)
_worker_task: asyncio.Task | None = None


async def _setting(chat_id: int, key: str, default: str = "false") -> str:
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT value FROM plugin_settings WHERE chat_id=? AND plugin='group_security' AND setting=?",
            (chat_id, key),
        )
        row = await cursor.fetchone()
    return str(row[0]) if row else default


async def _set_setting(chat_id: int, key: str, value: str) -> None:
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            "INSERT INTO plugin_settings(chat_id, plugin, setting, value) VALUES(?, 'group_security', ?, ?) "
            "ON CONFLICT(chat_id, plugin, setting) DO UPDATE SET value=excluded.value",
            (chat_id, key, value),
        )
        await db.commit()


async def _is_privileged(bot, chat_id: int, user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id, user_id)
    except Exception:
        return False
    if member.status in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}:
        return True
    return is_power_user(user_id) or await is_sudo_user(user_id, database_path)


def _all_denied_permissions() -> ChatPermissions:
    return ChatPermissions(
        can_send_messages=False,
        can_send_audios=False,
        can_send_documents=False,
        can_send_photos=False,
        can_send_videos=False,
        can_send_video_notes=False,
        can_send_voice_notes=False,
        can_send_polls=False,
        can_send_other_messages=False,
        can_add_web_page_previews=False,
    )


async def _start_lockdown(bot, chat_id: int) -> bool:
    try:
        chat = await bot.get_chat(chat_id)
        original = chat.permissions
        if original is None:
            log.warning("Raid lockdown skipped: group permissions unavailable chat_id=%s", chat_id)
            return False
        original_json = json.dumps(original.model_dump(exclude_none=True))
        async with aiosqlite.connect(database_path) as db:
            cursor = await db.execute(
                "SELECT original_permissions FROM group_security_locks WHERE chat_id=?",
                (chat_id,),
            )
            existing = await cursor.fetchone()
            if existing:
                # Extend an active lockdown without replacing the original permissions.
                await db.execute(
                    "UPDATE group_security_locks SET unlock_at=? WHERE chat_id=?",
                    (time.time() + RAID_LOCK_SECONDS, chat_id),
                )
            else:
                await db.execute(
                    "INSERT INTO group_security_locks(chat_id, original_permissions, unlock_at) VALUES(?, ?, ?)",
                    (chat_id, original_json, time.time() + RAID_LOCK_SECONDS),
                )
            await db.commit()
        await bot.set_chat_permissions(chat_id, _all_denied_permissions())
        await bot.send_message(
            chat_id,
            "🚨 <b>GARUDA Anti-Raid Lockdown</b>\n"
            "അൽപസമയത്തിനുള്ളിൽ അസാധാരണമായി നിരവധി അംഗങ്ങൾ join ചെയ്തു. "
            "Group-ൽ messaging താൽക്കാലികമായി നിയന്ത്രിച്ചു. Admin-മാർക്ക് തുടർന്നും നിയന്ത്രണം ഉണ്ടായിരിക്കും.",
        )
        log.warning("Automatic raid lockdown enabled chat_id=%s", chat_id)
        return True
    except Exception:
        log.exception("Could not apply raid lockdown chat_id=%s", chat_id)
        return False


async def _restore_lockdown(bot, chat_id: int, permissions_json: str) -> None:
    try:
        permissions = ChatPermissions(**json.loads(permissions_json))
        await bot.set_chat_permissions(chat_id, permissions)
        await bot.send_message(chat_id, "🔓 <b>GARUDA:</b> താൽക്കാലിക Anti-Raid lockdown അവസാനിച്ചു.")
    except Exception:
        log.exception("Could not restore group permissions after raid lockdown chat_id=%s", chat_id)


async def _clear_pending_captchas(bot, chat_id: int) -> None:
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT user_id FROM group_security_captchas WHERE chat_id=?",
            (chat_id,),
        )
        users = [int(row[0]) for row in await cursor.fetchall()]
        await db.execute("DELETE FROM group_security_captchas WHERE chat_id=?", (chat_id,))
        cursor = await db.execute(
            "SELECT original_permissions FROM group_security_locks WHERE chat_id=? AND unlock_at>?",
            (chat_id, time.time()),
        )
        lock = await cursor.fetchone()
        await db.commit()
    try:
        chat = await bot.get_chat(chat_id)
        permissions = ChatPermissions(**json.loads(lock[0])) if lock else (
            chat.permissions or ChatPermissions(can_send_messages=True)
        )
        for user_id in users:
            try:
                await bot.restrict_chat_member(chat_id, user_id, permissions=permissions)
            except Exception:
                log.exception("Could not clear CAPTCHA restriction chat_id=%s user_id=%s", chat_id, user_id)
    except Exception:
        log.exception("Could not restore CAPTCHA member permissions chat_id=%s", chat_id)


async def _end_raid_lockdown(bot, chat_id: int) -> None:
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT original_permissions FROM group_security_locks WHERE chat_id=?",
            (chat_id,),
        )
        lock = await cursor.fetchone()
        await db.execute("DELETE FROM group_security_locks WHERE chat_id=?", (chat_id,))
        await db.commit()
    if lock:
        await _restore_lockdown(bot, chat_id, lock[0])


async def _issue_captcha(update: ChatMemberUpdated) -> None:
    user = update.new_chat_member.user
    challenge = create_captcha()
    expires_at = time.time() + CAPTCHA_TTL_SECONDS
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "INSERT INTO group_security_captchas(chat_id, user_id, answer, expires_at) VALUES(?, ?, ?, ?) "
            "ON CONFLICT(chat_id, user_id) DO UPDATE SET answer=excluded.answer, attempts=0, expires_at=excluded.expires_at",
            (update.chat.id, user.id, challenge.answer, expires_at),
        )
        await db.commit()
        cursor = await db.execute(
            "SELECT challenge_id FROM group_security_captchas WHERE chat_id=? AND user_id=?",
            (update.chat.id, user.id),
        )
        challenge_id = (await cursor.fetchone())[0]

    await update.bot.restrict_chat_member(
        update.chat.id,
        user.id,
        permissions=_all_denied_permissions(),
        until_date=datetime.now(timezone.utc) + timedelta(seconds=CAPTCHA_TTL_SECONDS + 30),
    )
    rows = [
        [InlineKeyboardButton(text=str(option), callback_data=f"gsec:captcha:{challenge_id}:{option}")]
        for option in challenge.options
    ]
    await update.bot.send_message(
        update.chat.id,
        f"👋 Welcome, <a href=\"tg://user?id={user.id}\">{html.escape(user.full_name)}</a>!\n"
        f"🤖 Human verification: <b>{captcha_question(challenge)}</b> "
        f"{CAPTCHA_TTL_SECONDS // 60} മിനിറ്റിനുള്ളിൽ ശരിയായ ഉത്തരം തിരഞ്ഞെടുക്കുക.\n"
        "Verify ചെയ്യുന്നതുവരെ messages അയയ്ക്കാൻ കഴിയില്ല.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


@router.message(Command("security"))
async def security_command(message: Message) -> None:
    if not await require_moderation_access(message, database_path):
        return
    args = (message.text or "").split()
    mode = args[1].lower() if len(args) > 1 else "status"
    if mode in {"on", "off"}:
        enabled = "true" if mode == "on" else "false"
        if mode == "off":
            await _end_raid_lockdown(message.bot, message.chat.id)
            await _clear_pending_captchas(message.bot, message.chat.id)
        await _set_setting(message.chat.id, "enabled", enabled)
        for key in ("flood", "raid", "captcha"):
            await _set_setting(message.chat.id, key, enabled)
        await message.reply(f"🛡️ Group Security <b>{mode.upper()}</b>. Flood, Raid, CAPTCHA: {mode.upper()}.")
        return
    if mode in {"flood", "raid", "captcha"}:
        value = args[2].lower() if len(args) > 2 else ""
        if value not in {"on", "off"}:
            await message.reply(f"ഉപയോഗം: <code>/security {mode} on|off</code>")
            return
        if value == "off" and mode == "raid":
            await _end_raid_lockdown(message.bot, message.chat.id)
        if value == "off" and mode == "captcha":
            await _clear_pending_captchas(message.bot, message.chat.id)
        await _set_setting(message.chat.id, mode, "true" if value == "on" else "false")
        await _set_setting(message.chat.id, "enabled", "true" if any(
            [await _setting(message.chat.id, key) == "true" for key in ("flood", "raid", "captcha")]
        ) else "false")
        await message.reply(f"🛡️ Anti-{mode.title()} <b>{value.upper()}</b>.")
        return
    if mode == "status":
        values = {key: await _setting(message.chat.id, key) for key in ("enabled", "flood", "raid", "captcha")}
        await message.reply(
            "🛡️ <b>GARUDA Group Security</b>\n"
            f"Overall: <b>{'ON' if values['enabled']=='true' else 'OFF'}</b>\n"
            f"Anti-Flood: <b>{'ON' if values['flood']=='true' else 'OFF'}</b>\n"
            f"Anti-Raid: <b>{'ON' if values['raid']=='true' else 'OFF'}</b>\n"
            f"CAPTCHA: <b>{'ON' if values['captcha']=='true' else 'OFF'}</b>\n"
            "Limits: 7 messages / 8 seconds; 8 joins / 10 seconds; CAPTCHA timeout 2 minutes."
        )
        return
    await message.reply(
        "🛡️ <b>Group Security</b>\n"
        "<code>/security on|off|status</code>\n"
        "<code>/security flood on|off</code>\n"
        "<code>/security raid on|off</code>\n"
        "<code>/security captcha on|off</code>"
    )


@router.message(F.chat.type.in_({"group", "supergroup"}))
async def anti_flood_message(message: Message):
    if not database_path or message.chat.type not in {"group", "supergroup"}:
        return UNHANDLED
    if not message.from_user or message.from_user.is_bot:
        return UNHANDLED
    if message.text and message.text.lstrip().startswith("/"):
        return UNHANDLED
    if await _setting(message.chat.id, "enabled") != "true" or await _setting(message.chat.id, "flood") != "true":
        return UNHANDLED
    if await _is_privileged(message.bot, message.chat.id, message.from_user.id):
        return UNHANDLED

    now = time.time()
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            "DELETE FROM group_security_messages WHERE chat_id=? AND user_id=? AND created_at<?",
            (message.chat.id, message.from_user.id, now - 8),
        )
        await db.execute(
            "INSERT INTO group_security_messages(chat_id, user_id, message_id, created_at) VALUES(?, ?, ?, ?)",
            (message.chat.id, message.from_user.id, message.message_id, now),
        )
        cursor = await db.execute(
            "SELECT created_at FROM group_security_messages WHERE chat_id=? AND user_id=? ORDER BY created_at DESC LIMIT 7",
            (message.chat.id, message.from_user.id),
        )
        stamps = [float(row[0]) for row in await cursor.fetchall()]
        await db.commit()
    if not should_trigger_flood(stamps, now=now):
        return UNHANDLED
    try:
        await message.delete()
        await message.bot.restrict_chat_member(
            message.chat.id,
            message.from_user.id,
            permissions=_all_denied_permissions(),
            until_date=datetime.now(timezone.utc) + timedelta(seconds=FLOOD_MUTE_SECONDS),
        )
        await message.bot.send_message(
            message.chat.id,
            f"🚫 <a href=\"tg://user?id={message.from_user.id}\">{message.from_user.full_name}</a> "
            f"flooding കാരണം {FLOOD_MUTE_SECONDS} സെക്കൻഡ് mute ചെയ്തു.",
        )
        return None
    except Exception:
        log.exception("Anti-flood action failed chat_id=%s user_id=%s", message.chat.id, message.from_user.id)
        return UNHANDLED


@router.chat_member()
async def inspect_new_member(update: ChatMemberUpdated):
    if not database_path or update.chat.type not in {"group", "supergroup"}:
        return UNHANDLED
    user = update.new_chat_member.user
    if user.is_bot:
        return UNHANDLED
    old_status = update.old_chat_member.status
    new_status = update.new_chat_member.status
    joined = new_status in {ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR} and old_status in {
        ChatMemberStatus.LEFT, ChatMemberStatus.KICKED
    }
    if not joined or await _setting(update.chat.id, "enabled") != "true":
        return UNHANDLED

    now = time.time()
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            "DELETE FROM group_security_joins WHERE chat_id=? AND joined_at<?",
            (update.chat.id, now - RAID_WINDOW_SECONDS),
        )
        await db.execute(
            "INSERT INTO group_security_joins(chat_id, user_id, joined_at) VALUES(?, ?, ?)",
            (update.chat.id, user.id, now),
        )
        cursor = await db.execute(
            "SELECT joined_at FROM group_security_joins WHERE chat_id=?",
            (update.chat.id,),
        )
        stamps = [float(row[0]) for row in await cursor.fetchall()]
        await db.commit()

    if await _setting(update.chat.id, "raid") == "true" and should_trigger_raid(stamps, now=now):
        await _start_lockdown(update.bot, update.chat.id)
    if (
        await _setting(update.chat.id, "captcha") == "true"
        and new_status not in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}
    ):
        try:
            await _issue_captcha(update)
        except Exception:
            log.exception("Could not issue CAPTCHA chat_id=%s user_id=%s", update.chat.id, user.id)
    return UNHANDLED


@router.callback_query(F.data.startswith("gsec:captcha:"))
async def verify_captcha(callback: CallbackQuery) -> None:
    try:
        parts = callback.data.split(":")
        if len(parts) != 4:
            raise ValueError("invalid callback payload")
        challenge_id, answer = int(parts[2]), int(parts[3])
    except (AttributeError, ValueError):
        await callback.answer("Invalid verification.", show_alert=True)
        return
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT chat_id, user_id, answer, attempts, expires_at FROM group_security_captchas WHERE challenge_id=?",
            (challenge_id,),
        )
        row = await cursor.fetchone()
        if not row:
            await callback.answer("ഈ verification ഇനി active അല്ല.", show_alert=True)
            return
        chat_id, user_id, expected, attempts, expires_at = row
        if callback.from_user.id != user_id:
            await callback.answer("ഈ CAPTCHA മറ്റൊരു അംഗത്തിനുള്ളതാണ്.", show_alert=True)
            return
        if time.time() > float(expires_at):
            await db.execute("DELETE FROM group_security_captchas WHERE challenge_id=?", (challenge_id,))
            await db.commit()
            await callback.answer("സമയം കഴിഞ്ഞു. വീണ്ടും join ചെയ്യാൻ ശ്രമിക്കുക.", show_alert=True)
            return
        if answer != int(expected):
            attempts = int(attempts) + 1
            if attempts >= CAPTCHA_MAX_ATTEMPTS:
                await db.execute("DELETE FROM group_security_captchas WHERE challenge_id=?", (challenge_id,))
                await db.commit()
                try:
                    await callback.bot.ban_chat_member(chat_id, user_id)
                    await callback.bot.unban_chat_member(chat_id, user_id)
                except Exception:
                    log.exception("Failed to remove CAPTCHA-failed member chat_id=%s user_id=%s", chat_id, user_id)
                await callback.answer("പരിശോധന പരാജയപ്പെട്ടു. Group-ിൽ നിന്ന് നീക്കി.", show_alert=True)
                return
            await db.execute(
                "UPDATE group_security_captchas SET attempts=? WHERE challenge_id=?",
                (attempts, challenge_id),
            )
            await db.commit()
            await callback.answer(f"തെറ്റായ ഉത്തരം. {CAPTCHA_MAX_ATTEMPTS - attempts} ശ്രമങ്ങൾ ബാക്കി.", show_alert=True)
            return
        await db.execute("DELETE FROM group_security_captchas WHERE challenge_id=?", (challenge_id,))
        await db.commit()

    try:
        chat = await callback.bot.get_chat(chat_id)
        permissions = chat.permissions or ChatPermissions(can_send_messages=True)
        # If a raid lockdown is active, restore the pre-lockdown member defaults.
        async with aiosqlite.connect(database_path) as db:
            cursor = await db.execute(
                "SELECT original_permissions FROM group_security_locks WHERE chat_id=? AND unlock_at>?",
                (chat_id, time.time()),
            )
            lock = await cursor.fetchone()
        if lock:
            permissions = ChatPermissions(**json.loads(lock[0]))
        await callback.bot.restrict_chat_member(chat_id, user_id, permissions=permissions)
        await callback.message.edit_text("✅ CAPTCHA verified. Welcome to the group!")
        await callback.answer("Verification complete.")
    except Exception:
        log.exception("Could not release CAPTCHA restriction chat_id=%s user_id=%s", chat_id, user_id)
        await callback.answer("Verification കഴിഞ്ഞു; permission restore ചെയ്യാൻ admin സഹായം ആവശ്യമാണ്.", show_alert=True)


async def security_worker(bot) -> None:
    while True:
        try:
            now = time.time()
            async with aiosqlite.connect(database_path) as db:
                cursor = await db.execute(
                    "SELECT challenge_id, chat_id, user_id FROM group_security_captchas WHERE expires_at<=?",
                    (now,),
                )
                expired = await cursor.fetchall()
                await db.executemany(
                    "DELETE FROM group_security_captchas WHERE challenge_id=?",
                    [(row[0],) for row in expired],
                )
                cursor = await db.execute(
                    "SELECT chat_id, original_permissions FROM group_security_locks WHERE unlock_at<=?",
                    (now,),
                )
                locks = await cursor.fetchall()
                await db.executemany(
                    "DELETE FROM group_security_locks WHERE chat_id=?",
                    [(row[0],) for row in locks],
                )
                await db.commit()
            for _challenge_id, chat_id, user_id in expired:
                try:
                    await bot.ban_chat_member(chat_id, user_id)
                    await bot.unban_chat_member(chat_id, user_id)
                except Exception:
                    log.exception("Could not remove CAPTCHA timeout user chat_id=%s user_id=%s", chat_id, user_id)
            for chat_id, permissions_json in locks:
                await _restore_lockdown(bot, chat_id, permissions_json)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Group security worker iteration failed")
        await asyncio.sleep(10)


def start_security_worker(bot) -> None:
    global _worker_task
    if _worker_task is None or _worker_task.done():
        _worker_task = asyncio.create_task(security_worker(bot), name="garuda-group-security")


async def stop_security_worker() -> None:
    global _worker_task
    if _worker_task is not None:
        _worker_task.cancel()
        try:
            await _worker_task
        except asyncio.CancelledError:
            pass
        _worker_task = None
