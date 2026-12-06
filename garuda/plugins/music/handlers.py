from __future__ import annotations

import html
import logging
import os
import aiosqlite
from urllib.parse import urlparse
from pathlib import Path

from aiogram import F, Router
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import CallbackQuery, FSInputFile, Message

from . import service as music_runtime
from .radio import RADIO_STATIONS

router = Router(name="music")
log = logging.getLogger(__name__)


def _service():
    if music_runtime.music_service is None:
        raise RuntimeError("Music service has not been initialized.")
    return music_runtime.music_service


async def _edit_status_or_reply(status: Message, original: Message, text: str) -> None:
    """Edit a text status; send a fresh reply if Telegram says it has no text."""
    try:
        await status.edit_text(text)
    except TelegramBadRequest as exc:
        if "there is no text in the message to edit" not in str(exc).lower():
            raise
        await original.reply(text)


async def _admin_only(message: Message) -> bool:
    if message.chat.type not in {"group", "supergroup"}:
        await message.answer("⚠️ Music commands group-ൽ മാത്രം ഉപയോഗിക്കാം.")
        return False
    if not message.from_user:
        await message.reply("⚠️ User identity ലഭ്യമല്ല.")
        return False
    try:
        member = await message.bot.get_chat_member(message.chat.id, message.from_user.id)
        if member.status not in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}:
            await message.reply("⛔ ഈ playback control ഉപയോഗിക്കാൻ group admin ആയിരിക്കണം.")
            return False
        return True
    except Exception as exc:
        await message.reply(f"❌ Admin permission പരിശോധിക്കാനായില്ല: <code>{html.escape(str(exc)[:160])}</code>")
        return False


@router.message(Command("play", "vplay", "gplay"))
async def play_command(message: Message) -> None:
    if message.chat.type not in {"group", "supergroup"}:
        await message.answer("⚠️ Music commands group-ൽ മാത്രം ഉപയോഗിക്കാം.")
        return
    query = (message.text or "").partition(" ")[2].strip()
    if not query:
        await message.reply("🎧 Audio: /play song name\n🎬 Voice Chat video: /vplay song name\n🎞️ Group video + Voice Chat audio: /gplay song name")
        return
    status = await message.reply("🔎 YouTube-ൽ തിരയുന്നു…")
    try:
        service = _service()
        song = await service.search(query)
        command = (message.text or "").split(maxsplit=1)[0].split("@")[0].lower()
        song["video"] = command == "/vplay"
        song["group_video"] = command == "/gplay"
        song["requester_id"] = message.from_user.id if message.from_user else None
        song["requester"] = message.from_user.full_name if message.from_user else "Group member"
        if song["group_video"]:
            # The service posts this native Telegram video only when the track
            # reaches the head of the queue, not when it is merely enqueued.
            service.bot = message.bot
            song["reply_to_message_id"] = message.message_id
        service.bot = message.bot
        await service.enqueue(message.chat.id, song)
        if message.chat.id not in service.player_messages:
            await service.attach_player_message(message.chat.id, status)
        else:
            await status.delete()
            await service._update_player(message.chat.id)
    except Exception as exc:
        log.exception("Music play request failed")
        await _edit_status_or_reply(status, message, f"❌ Play request പരാജയപ്പെട്ടു: <code>{html.escape(str(exc)[:250])}</code>")



@router.message(F.audio | (F.document & F.document.mime_type.startswith("audio/")))
async def telegram_audio_autoplay(message: Message) -> None:
    """Automatically queue audio files posted in the group."""
    if message.chat.type not in {"group", "supergroup"}:
        return
    media = message.audio or message.document
    if not media:
        return
    file_size = getattr(media, "file_size", None)
    if file_size and file_size > 20 * 1024 * 1024:
        await message.reply("⚠️ Telegram Bot API വഴി 20 MB-ൽ കൂടുതലുള്ള audio download ചെയ്യാൻ കഴിയില്ല.")
        return

    status = await message.reply("📥 Telegram audio സ്വീകരിക്കുന്നു…")
    try:
        service = _service()
        service.bot = message.bot
        service.download_dir.mkdir(parents=True, exist_ok=True)
        telegram_file = await message.bot.get_file(media.file_id)
        extension = Path(getattr(media, "file_name", "") or "").suffix.lower()
        if extension not in {".mp3", ".m4a", ".aac", ".ogg", ".opus", ".wav", ".flac"}:
            extension = ".audio"
        destination = service.download_dir / f"telegram_{message.chat.id}_{message.message_id}{extension}"
        await message.bot.download_file(telegram_file.file_path, destination=destination)

        duration_seconds = int(getattr(message.audio, "duration", 0) or 0)
        if duration_seconds:
            duration = (
                f"{duration_seconds // 3600}:{(duration_seconds % 3600) // 60:02d}:{duration_seconds % 60:02d}"
                if duration_seconds >= 3600
                else f"{duration_seconds // 60}:{duration_seconds % 60:02d}"
            )
        else:
            duration = "Unknown"
        title = (
            getattr(message.audio, "title", None)
            or getattr(media, "file_name", None)
            or "Telegram Audio"
        )
        song = {
            "title": title,
            "duration": duration,
            "local_path": str(destination),
            "video": False,
            "source": "telegram",
            "requester_id": message.from_user.id if message.from_user else None,
            "requester": message.from_user.full_name if message.from_user else "Group member",
        }
        await service.enqueue(message.chat.id, song)
        if message.chat.id not in service.player_messages:
            await service.attach_player_message(message.chat.id, status)
        else:
            await status.delete()
            await service._update_player(message.chat.id)
    except Exception as exc:
        log.exception("Telegram audio auto-play failed")
        await _edit_status_or_reply(
            status, message,
            f"❌ Telegram audio play ചെയ്യാനായില്ല: <code>{html.escape(str(exc)[:220])}</code>"
        )


@router.message(Command("stream"))
async def stream_command(message: Message) -> None:
    if message.chat.type not in {"group", "supergroup"}:
        await message.answer("⚠️ Live stream group voice chat-ൽ മാത്രം ഉപയോഗിക്കാം.")
        return
    if not await _admin_only(message):
        return
    source_url = (message.text or "").partition(" ")[2].strip()
    if not source_url:
        await message.reply(
            "📡 <b>Live Stream</b>\n"
            "ഉപയോഗം: <code>/stream https://live-stream-url</code>\n"
            "YouTube Live page അല്ലെങ്കിൽ direct HLS/MP4 stream URL നൽകാം."
        )
        return
    status = await message.reply("📡 Live stream resolve ചെയ്യുന്നു…")
    try:
        service = _service()
        service.bot = message.bot
        live = await service.resolve_live_stream(source_url)
        await service.play_live_stream(message.chat.id, live)
        if message.chat.id not in service.player_messages:
            await service.attach_player_message(message.chat.id, status)
        else:
            await status.delete()
            await service._update_player(message.chat.id)
    except Exception as exc:
        log.exception("Live stream request failed")
        await _edit_status_or_reply(
            status, message,
            f"❌ Live stream start ചെയ്യാനായില്ല: <code>{html.escape(str(exc)[:220])}</code>"
        )


@router.callback_query(F.data.startswith("music:"))
async def music_player_callback(callback: CallbackQuery) -> None:
    if not callback.message or not callback.data:
        await callback.answer("Player message unavailable.", show_alert=True)
        return
    try:
        _, action, raw_chat_id = callback.data.split(":", 2)
        chat_id = int(raw_chat_id)
    except (ValueError, TypeError):
        await callback.answer("Invalid player action.", show_alert=True)
        return
    if callback.message.chat.id != chat_id or not callback.from_user:
        await callback.answer("This player belongs to another chat.", show_alert=True)
        return
    try:
        member = await callback.bot.get_chat_member(chat_id, callback.from_user.id)
        if member.status not in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}:
            await callback.answer("Group admins only.", show_alert=True)
            return
        service = _service()
        if action == "play":
            await service.restart_current(chat_id)
            await callback.answer("Track restarted.")
        elif action == "resume":
            await service.resume(chat_id)
            await callback.answer("Playback resumed.")
        elif action == "pause":
            await service.pause(chat_id)
            await callback.answer("Playback paused.")
        elif action == "skip":
            await service.skip(chat_id)
            await callback.answer("Skipped to the next track.")
        elif action == "stop":
            await service.stop_chat(chat_id)
            await callback.answer("Playback stopped.")
        elif action == "video":
            mode = await service.toggle_current_media_mode(chat_id)
            await callback.answer("Switched to " + mode + " in the voice chat.")
        elif action == "stream_mode":
            mode = await service.toggle_live_stream_mode(chat_id)
            await callback.answer("Switched to " + ("video" if mode == "video" else "audio") + " mode.")
        else:
            await callback.answer("Unknown player action.", show_alert=True)
    except Exception as exc:
        log.exception("Music player button failed")
        await callback.answer(str(exc)[:180], show_alert=True)


@router.message(Command("pause"))
async def pause_command(message: Message) -> None:
    if not await _admin_only(message):
        return
    try:
        await _service().pause(message.chat.id)
        await message.reply("⏸️ Playback paused.")
    except Exception as exc:
        await message.reply(f"❌ Pause failed: <code>{html.escape(str(exc)[:200])}</code>")


@router.message(Command("resume"))
async def resume_command(message: Message) -> None:
    if not await _admin_only(message):
        return
    try:
        await _service().resume(message.chat.id)
        await message.reply("▶️ Playback resumed.")
    except Exception as exc:
        await message.reply(f"❌ Resume failed: <code>{html.escape(str(exc)[:200])}</code>")


@router.message(Command("skip"))
async def skip_command(message: Message) -> None:
    if not await _admin_only(message):
        return
    try:
        await _service().skip(message.chat.id)
        await message.reply("⏭️ Skipped.")
    except Exception as exc:
        await message.reply(f"❌ Skip failed: <code>{html.escape(str(exc)[:200])}</code>")


@router.message(Command("stop"))
async def stop_command(message: Message) -> None:
    if not await _admin_only(message):
        return
    try:
        await _service().stop_chat(message.chat.id)
        await message.reply("⏹️ Playback stopped and queue cleared.")
    except Exception as exc:
        await message.reply(f"❌ Stop failed: <code>{html.escape(str(exc)[:200])}</code>")


@router.message(Command("queue"))
async def queue_command(message: Message) -> None:
    if message.chat.type not in {"group", "supergroup"}:
        await message.answer("⚠️ Queue group-ൽ മാത്രം കാണാം.")
        return
    try:
        await message.reply(_service().queue_text(message.chat.id))
    except Exception as exc:
        await message.reply(f"❌ Queue unavailable: <code>{html.escape(str(exc)[:200])}</code>")

@router.message(Command("download"))
async def download_command(message: Message) -> None:
    if message.chat.type not in {"group", "supergroup"}:
        await message.answer("⚠️ Download command group-ൽ മാത്രം ഉപയോഗിക്കാം.")
        return
    query = (message.text or "").partition(" ")[2].strip()
    if not query:
        await message.reply("📥 ഉപയോഗം: /download song name അല്ലെങ്കിൽ YouTube link")
        return
    status = await message.reply("🔎 YouTube audio തയ്യാറാക്കുന്നു…")
    try:
        service = _service()
        song = await service.search(query)
        path = await service.resolve(song)
        if os.path.getsize(path) > 50 * 1024 * 1024:
            raise RuntimeError("Telegram Bot API-യുടെ 50 MB audio upload limit കടക്കുന്നു.")
        await message.bot.send_audio(
            chat_id=message.chat.id,
            audio=FSInputFile(path),
            title=song["title"][:64],
            caption=f"📥 <b>{html.escape(song['title'][:150])}</b>\nGARUDA YouTube Download",
            reply_to_message_id=message.message_id,
        )
        await status.delete()
    except Exception as exc:
        log.exception("Music download request failed")
        await status.edit_text(f"❌ Download പരാജയപ്പെട്ടു: <code>{html.escape(str(exc)[:220])}</code>")


@router.message(Command("karaoke"))
async def karaoke_command(message: Message) -> None:
    if message.chat.type not in {"group", "supergroup"}:
        await message.answer("⚠️ Karaoke command group-ൽ മാത്രം ഉപയോഗിക്കാം.")
        return
    query = (message.text or "").partition(" ")[2].strip()
    if not query:
        await message.reply("🎤 ഉപയോഗം: /karaoke song name അല്ലെങ്കിൽ YouTube link")
        return
    status = await message.reply("🎤 Karaoke version തയ്യാറാക്കുന്നു…")
    try:
        from .karaoke import make_karaoke

        service = _service()
        song = await service.search(query)
        source = await service.resolve(song)
        instrumental = await make_karaoke(source)
        if os.path.getsize(instrumental) > 50 * 1024 * 1024:
            raise RuntimeError("Karaoke file Telegram-ന്റെ 50 MB upload limit കടക്കുന്നു.")
        await message.bot.send_audio(
            chat_id=message.chat.id,
            audio=FSInputFile(instrumental),
            title=f"{song['title']} (Karaoke)"[:64],
            caption=(
                f"🎤 <b>{html.escape(song['title'][:150])}</b>\n"
                "Instrumental approximation — vocals may remain depending on the original mix."
            ),
            reply_to_message_id=message.message_id,
        )
        await status.delete()
    except Exception as exc:
        log.exception("Karaoke generation failed")
        await status.edit_text(f"❌ Karaoke തയ്യാറാക്കാനായില്ല: <code>{html.escape(str(exc)[:220])}</code>")




async def _custom_radio_stations() -> list[dict]:
    service = _service()
    async with aiosqlite.connect(service.settings.database_path) as db:
        cursor = await db.execute(
            "SELECT id, name, url FROM music_radio_stations ORDER BY id"
        )
        rows = await cursor.fetchall()
    return [
        {"id": str(row[0]), "name": row[1], "url": row[2]}
        for row in rows
    ]


async def _find_radio_station(argument: str) -> dict | None:
    value = argument.strip()
    station = RADIO_STATIONS.get(value.lower())
    if station:
        return {"name": station["name"], "url": station["url"]}
    parsed = urlparse(value)
    if parsed.scheme in {"http", "https"} and parsed.hostname and not parsed.username and not parsed.password:
        return {"name": "Custom stream", "url": value}
    custom = await _custom_radio_stations()
    for item in custom:
        if value == item["id"] or value.casefold() == item["name"].casefold():
            return item
    return None


@router.message(Command("addstation"))
async def add_station_command(message: Message) -> None:
    if message.chat.type not in {"group", "supergroup"}:
        await message.answer("⚠️ Radio stations group-ൽ മാത്രം add ചെയ്യാം.")
        return
    if not await _admin_only(message):
        return
    payload = (message.text or "").partition(" ")[2].strip()
    if "|" not in payload:
        await message.reply(
            "📻 <b>Usage</b>\n"
            "<code>/addstation Station Name | https://stream-url</code>\n\n"
            "Example: <code>/addstation Kerala FM | https://example.com/live.mp3</code>"
        )
        return
    name, url = (part.strip() for part in payload.split("|", 1))
    parsed = urlparse(url)
    if not name or len(name) > 60 or any(ord(char) < 32 for char in name):
        await message.reply("❌ Station name 1–60 characters ആയിരിക്കണം.")
        return
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        await message.reply("❌ Valid HTTP(S) stream URL നൽകുക.")
        return
    if any(item["name"].casefold() == name.casefold() for item in RADIO_STATIONS.values()):
        await message.reply("⚠️ ഈ station name ഇതിനകം ഉണ്ട്.")
        return
    try:
        service = _service()
        async with aiosqlite.connect(service.settings.database_path) as db:
            cursor = await db.execute(
                "INSERT INTO music_radio_stations(name, url, added_by) VALUES (?, ?, ?)",
                (name, url, message.from_user.id if message.from_user else None),
            )
            station_id = cursor.lastrowid
            await db.commit()
        await message.reply(
            f"✅ <b>Radio station added!</b>\n"
            f"📻 {html.escape(name)}\n"
            f"🆔 ID: <code>{station_id}</code>\n"
            f"Play: <code>/radio {station_id}</code>"
        )
    except aiosqlite.IntegrityError:
        await message.reply("⚠️ ഈ station name ഇതിനകം add ചെയ്തിട്ടുണ്ട്.")
    except Exception as exc:
        log.exception("Could not add custom radio station")
        await message.reply(f"❌ Station add failed: <code>{html.escape(str(exc)[:180])}</code>")


@router.message(Command("stations"))
async def stations_command(message: Message) -> None:
    if message.chat.type not in {"group", "supergroup"}:
        await message.answer("⚠️ Stations group-ൽ മാത്രം കാണാം.")
        return
    lines = ["📻 <b>GARUDA RADIO STATIONS</b>", "━━━━━━━━━━━━━━━━━━━━"]
    lines.extend(
        f"• <code>{html.escape(key)}</code> — {html.escape(item['name'])}"
        for key, item in RADIO_STATIONS.items()
    )
    custom = await _custom_radio_stations()
    if custom:
        lines.append("\n<b>➕ Custom stations</b>")
        lines.extend(
            f"• <code>{item['id']}</code> — {html.escape(item['name'])}"
            for item in custom
        )
    lines.append("\nPlay: <code>/radio station_id</code> or <code>/radio station name</code>")
    lines.append("Add: <code>/addstation Name | https://stream-url</code>")
    await message.reply("\n".join(lines))


@router.message(Command("nowplaying"))
async def nowplaying_command(message: Message) -> None:
    radio = _service().current_radio.get(message.chat.id)
    if not radio:
        await message.reply("📻 ഇപ്പോൾ radio stream ഒന്നും play ചെയ്യുന്നില്ല.")
        return
    await message.reply(
        f"📻 <b>Now Playing</b>\n"
        f"Station: <b>{html.escape(radio['name'])}</b>\n"
        f"Stream: <code>{html.escape(radio['url'])}</code>"
    )


@router.message(Command("stopradio"))
async def stop_radio_command(message: Message) -> None:
    if not await _admin_only(message):
        return
    try:
        await _service().stop_radio(message.chat.id)
        await message.reply("⏹️ Radio stopped. Userbot voice chat-ൽ തന്നെ തുടരും.")
    except Exception as exc:
        await message.reply(f"❌ Radio stop failed: <code>{html.escape(str(exc)[:180])}</code>")


@router.message(Command("radio"))
async def radio_command(message: Message) -> None:
    if message.chat.type not in {"group", "supergroup"}:
        await message.answer("⚠️ Radio group-ൽ മാത്രം ഉപയോഗിക്കാം.")
        return
    argument = (message.text or "").partition(" ")[2].strip()
    if not argument:
        await stations_command(message)
        return
    if argument.casefold() in {"stop", "off"}:
        await stop_radio_command(message)
        return
    if not await _admin_only(message):
        return
    station = await _find_radio_station(argument)
    if station is None:
        await message.reply("❓ Station കണ്ടെത്താനായില്ല. <code>/stations</code> അയച്ച് list കാണുക.")
        return
    status = await message.reply(f"📻 <b>{html.escape(station['name'])}</b> connect ചെയ്യുന്നു…")
    try:
        await _service().play_radio(message.chat.id, station["url"], station["name"])
        await status.edit_text(f"📻 <b>{html.escape(station['name'])}</b> ഇപ്പോൾ Voice Chat-ൽ live ആണ്.")
    except Exception as exc:
        log.exception("Radio playback failed")
        await status.edit_text(f"❌ Radio start പരാജയപ്പെട്ടു: <code>{html.escape(str(exc)[:220])}</code>")

