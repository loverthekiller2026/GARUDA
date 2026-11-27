from __future__ import annotations

import html
import logging

import aiosqlite
from aiogram import F, Router
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from . import service as music_runtime
from ..management.permissions import is_power_user

router = Router(name="remote_music")
log = logging.getLogger(__name__)

database_path: str | None = None
# Selection is intentionally session-local. A restart clears stale targets; every
# command and callback still revalidates group membership and the caller's role.
selected_groups: dict[int, int] = {}


def _service():
    if music_runtime.music_service is None:
        raise RuntimeError("Music service has not been initialized.")
    return music_runtime.music_service


async def _save_remote_group(chat_id: int, title: str, enabled_by: int) -> None:
    if not database_path:
        raise RuntimeError("Remote control database is not configured.")
    async with aiosqlite.connect(database_path) as db:
        await db.execute(
            """
            INSERT INTO remote_control_groups(chat_id, title, enabled_by)
            VALUES (?, ?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET
                title=excluded.title, enabled_by=excluded.enabled_by,
                enabled_at=CURRENT_TIMESTAMP
            """,
            (chat_id, title, enabled_by),
        )
        await db.commit()


async def _remove_remote_group(chat_id: int) -> None:
    if not database_path:
        raise RuntimeError("Remote control database is not configured.")
    async with aiosqlite.connect(database_path) as db:
        await db.execute("DELETE FROM remote_control_groups WHERE chat_id=?", (chat_id,))
        await db.commit()


async def _registered_groups() -> list[tuple[int, str]]:
    if not database_path:
        return []
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT chat_id, title FROM remote_control_groups ORDER BY title COLLATE NOCASE"
        )
        return [(int(row[0]), str(row[1])) for row in await cursor.fetchall()]


async def _bot_is_in_group(bot, chat_id: int) -> bool:
    try:
        me = await bot.get_me()
        member = await bot.get_chat_member(chat_id, me.id)
        return member.status not in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}
    except TelegramAPIError:
        return False


async def _user_can_control(bot, user_id: int, chat_id: int) -> bool:
    if not database_path:
        return False
    async with aiosqlite.connect(database_path) as db:
        cursor = await db.execute(
            "SELECT 1 FROM remote_control_groups WHERE chat_id=?", (chat_id,)
        )
        if await cursor.fetchone() is None:
            return False
    if not await _bot_is_in_group(bot, chat_id):
        return False
    if is_power_user(user_id):
        return True
    try:
        member = await bot.get_chat_member(chat_id, user_id)
    except TelegramAPIError:
        return False
    return member.status in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}


async def _accessible_groups(bot, user_id: int) -> list[tuple[int, str]]:
    accessible = []
    for chat_id, title in await _registered_groups():
        if await _user_can_control(bot, user_id, chat_id):
            accessible.append((chat_id, title))
    return accessible


def _group_picker(groups: list[tuple[int, str]]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(
            text=f"🎵 {title[:48]}",
            callback_data=f"remote:select:{chat_id}",
        )]
        for chat_id, title in groups
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _remote_keyboard(chat_id: int, service) -> InlineKeyboardMarkup:
    live = service.live_streams.get(chat_id)
    song = service.current_songs.get(chat_id)
    if live:
        mode_label = "🔊 Audio" if live.get("mode") == "video" else "🎬 Video"
        mode_action = "stream_mode"
    else:
        mode_label = "🔊 Audio" if song and song.get("video") else "🎬 Video"
        mode_action = "video"
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="▶️ Play", callback_data=f"remote:action:play:{chat_id}"),
            InlineKeyboardButton(text="⏸ Pause", callback_data=f"remote:action:pause:{chat_id}"),
            InlineKeyboardButton(text="▶️ Resume", callback_data=f"remote:action:resume:{chat_id}"),
        ],
        [
            InlineKeyboardButton(text="⏭ Skip", callback_data=f"remote:action:skip:{chat_id}"),
            InlineKeyboardButton(text="⏹ Stop", callback_data=f"remote:action:stop:{chat_id}"),
            InlineKeyboardButton(text=mode_label, callback_data=f"remote:action:{mode_action}:{chat_id}"),
        ],
        [
            InlineKeyboardButton(text="📋 Queue", callback_data=f"remote:action:queue:{chat_id}"),
            InlineKeyboardButton(text="🔄 Refresh", callback_data=f"remote:action:refresh:{chat_id}"),
            InlineKeyboardButton(text="↩️ Groups", callback_data="remote:home"),
        ],
    ])


def _remote_text(chat_id: int, title: str, service) -> str:
    return (
        f"🎛 <b>GARUDA REMOTE PLAYER</b>\n"
        f"📍 <b>{html.escape(title)}</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"{service._player_text(chat_id)}\n\n"
        "Commands in this PM: <code>/play song name</code> · <code>/vplay song name</code>"
    )


async def _show_group_picker(message: Message) -> None:
    user = message.from_user
    if not user:
        await message.answer("User identity ലഭ്യമല്ല.")
        return
    groups = await _accessible_groups(message.bot, user.id)
    if not groups:
        await message.answer(
            "🔒 Remote Control ഉപയോഗിക്കാവുന്ന registered group ഒന്നും കണ്ടെത്തിയില്ല.\n"
            "Group-ൽ admin <code>/remote enable</code> അയച്ച് register ചെയ്യണം."
        )
        return
    await message.answer(
        "🎛 <b>GARUDA REMOTE CONTROL</b>\n"
        "Control ചെയ്യേണ്ട group തിരഞ്ഞെടുക്കുക:",
        reply_markup=_group_picker(groups),
    )


@router.message(Command("remote"))
async def remote_command(message: Message) -> None:
    if message.chat.type in {"group", "supergroup"}:
        user = message.from_user
        if not user:
            await message.reply("User identity ലഭ്യമല്ല.")
            return
        try:
            member = await message.bot.get_chat_member(message.chat.id, user.id)
        except TelegramAPIError:
            await message.reply("❌ Group admin permission പരിശോധിക്കാനായില്ല.")
            return
        if member.status not in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}:
            await message.reply("⛔ Group admin-മാർക്ക് മാത്രം Remote Control enable/disable ചെയ്യാം.")
            return
        action = (message.text or "").partition(" ")[2].strip().lower()
        if action == "enable":
            await _save_remote_group(message.chat.id, message.chat.title or str(message.chat.id), user.id)
            await message.reply(
                "✅ ഈ group Remote Control-നായി register ചെയ്തു.\n"
                "ഇനി authorized admin-മാർക്ക് PM-ൽ <code>/remote</code> ഉപയോഗിക്കാം."
            )
        elif action == "disable":
            await _remove_remote_group(message.chat.id)
            await message.reply("✅ ഈ group Remote Control-ൽ നിന്ന് remove ചെയ്തു.")
        else:
            await message.reply(
                "🎛 <b>Remote Control Setup</b>\n"
                "<code>/remote enable</code> — ഈ group register ചെയ്യുക\n"
                "<code>/remote disable</code> — registration remove ചെയ്യുക"
            )
        return
    if message.chat.type == "private":
        await _show_group_picker(message)


@router.callback_query(F.data.startswith("remote:"))
async def remote_callback(callback: CallbackQuery) -> None:
    if not callback.message or not callback.data or not callback.from_user:
        await callback.answer("Remote panel unavailable.", show_alert=True)
        return
    if callback.message.chat.type != "private":
        await callback.answer("Remote controls are available in PM only.", show_alert=True)
        return

    parts = callback.data.split(":", 3)
    if len(parts) == 2 and parts[1] == "home":
        await callback.answer()
        await _show_group_picker(callback.message)
        return

    if len(parts) == 3 and parts[1] == "select":
        try:
            chat_id = int(parts[2])
        except ValueError:
            await callback.answer("Invalid group.", show_alert=True)
            return
        if not await _user_can_control(callback.bot, callback.from_user.id, chat_id):
            await callback.answer("ഈ group control ചെയ്യാൻ നിങ്ങൾക്ക് permission ഇല്ല.", show_alert=True)
            return
        title = next((name for group_id, name in await _registered_groups() if group_id == chat_id), None)
        if title is None:
            await callback.answer("ഈ group Remote Control-ൽ register ചെയ്തിട്ടില്ല.", show_alert=True)
            return
        selected_groups[callback.from_user.id] = chat_id
        service = _service()
        service.bot = callback.bot
        await callback.message.edit_text(
            _remote_text(chat_id, title, service),
            reply_markup=_remote_keyboard(chat_id, service),
        )
        await callback.answer("Group selected.")
        return

    if len(parts) != 4 or parts[1] != "action":
        await callback.answer("Invalid remote action.", show_alert=True)
        return
    action = parts[2]
    try:
        chat_id = int(parts[3])
    except ValueError:
        await callback.answer("Invalid group.", show_alert=True)
        return
    if selected_groups.get(callback.from_user.id) != chat_id:
        await callback.answer("ആദ്യം /remote വഴി group select ചെയ്യുക.", show_alert=True)
        return
    if not await _user_can_control(callback.bot, callback.from_user.id, chat_id):
        await callback.answer("Permission denied or GARUDA is no longer in this group.", show_alert=True)
        return

    service = _service()
    service.bot = callback.bot
    try:
        if action == "play":
            await service.restart_current(chat_id)
            answer = "Track restarted."
        elif action == "pause":
            await service.pause(chat_id)
            answer = "Playback paused."
        elif action == "resume":
            await service.resume(chat_id)
            answer = "Playback resumed."
        elif action == "skip":
            await service.skip(chat_id)
            answer = "Skipped."
        elif action == "stop":
            await service.stop_chat(chat_id)
            answer = "Playback stopped."
        elif action == "video":
            mode = await service.toggle_current_media_mode(chat_id)
            answer = f"Switched to {mode}."
        elif action == "stream_mode":
            mode = await service.toggle_live_stream_mode(chat_id)
            answer = f"Switched to {mode}."
        elif action == "queue":
            await callback.message.edit_text(
                f"📋 <b>QUEUE</b> · <code>{chat_id}</code>\n\n{service.queue_text(chat_id)}",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="⬅️ Back to Player", callback_data=f"remote:action:refresh:{chat_id}")],
                    [InlineKeyboardButton(text="↩️ Groups", callback_data="remote:home")],
                ]),
            )
            await callback.answer("Queue updated.")
            return
        elif action == "refresh":
            answer = "Player refreshed."
        else:
            await callback.answer("Unknown remote action.", show_alert=True)
            return

        title = next((name for group_id, name in await _registered_groups() if group_id == chat_id), str(chat_id))
        await callback.message.edit_text(
            _remote_text(chat_id, title, service),
            reply_markup=_remote_keyboard(chat_id, service),
        )
        await callback.answer(answer)
    except Exception as exc:
        log.exception("Remote music action failed for group %s", chat_id)
        await callback.answer(str(exc)[:180], show_alert=True)


async def _selected_group_for(message: Message) -> int | None:
    user = message.from_user
    if not user:
        return None
    chat_id = selected_groups.get(user.id)
    if chat_id is None:
        await message.answer("ആദ്യം PM-ൽ <code>/remote</code> അയച്ച് group select ചെയ്യുക.")
        return None
    if not await _user_can_control(message.bot, user.id, chat_id):
        selected_groups.pop(user.id, None)
        await message.answer("⛔ ഈ group-ലുള്ള Remote Control permission ഇല്ലാതായി. വീണ്ടും /remote ഉപയോഗിക്കുക.")
        return None
    return chat_id


@router.message(Command("play", "vplay"), F.chat.type == "private")
async def remote_play_command(message: Message) -> None:
    query = (message.text or "").partition(" ")[2].strip()
    if not query:
        await message.answer("🎧 <code>/play song name</code> · 🎬 <code>/vplay song name</code>")
        return
    chat_id = await _selected_group_for(message)
    if chat_id is None:
        return
    status = await message.answer("🔎 Song search ചെയ്യുന്നു…")
    try:
        service = _service()
        service.bot = message.bot
        song = await service.search(query)
        command = (message.text or "").split(maxsplit=1)[0].split("@")[0].lower()
        song["video"] = command == "/vplay"
        song["requester_id"] = message.from_user.id if message.from_user else None
        song["requester"] = message.from_user.full_name if message.from_user else "Remote user"
        await service.enqueue(chat_id, song)
        title = next((name for group_id, name in await _registered_groups() if group_id == chat_id), str(chat_id))
        await status.edit_text(
            _remote_text(chat_id, title, service),
            reply_markup=_remote_keyboard(chat_id, service),
        )
    except Exception as exc:
        log.exception("Remote play request failed for group %s", chat_id)
        await status.edit_text(f"❌ Play request പരാജയപ്പെട്ടു: <code>{html.escape(str(exc)[:220])}</code>")


@router.message(Command("pause", "resume", "skip", "stop", "queue"), F.chat.type == "private")
async def remote_control_command(message: Message) -> None:
    chat_id = await _selected_group_for(message)
    if chat_id is None:
        return
    command = (message.text or "").split(maxsplit=1)[0].split("@")[0].lower().lstrip("/")
    service = _service()
    service.bot = message.bot
    try:
        if command == "pause":
            await service.pause(chat_id)
        elif command == "resume":
            await service.resume(chat_id)
        elif command == "skip":
            await service.skip(chat_id)
        elif command == "stop":
            await service.stop_chat(chat_id)
        text = service.queue_text(chat_id) if command == "queue" else service._player_text(chat_id)
        title = next((name for group_id, name in await _registered_groups() if group_id == chat_id), str(chat_id))
        await message.answer(
            f"🎛 <b>{html.escape(title)}</b>\n\n{text}",
            reply_markup=_remote_keyboard(chat_id, service),
        )
    except Exception as exc:
        await message.answer(f"❌ Remote command failed: <code>{html.escape(str(exc)[:200])}</code>")
