from __future__ import annotations

import html
import logging
import os

from aiogram import Router
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import FSInputFile, Message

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
        count = await service.enqueue(message.chat.id, song)
        playback_type = (
            "🎞️ Group video + Voice Chat audio"
            if song["group_video"]
            else "🎬 Video in Voice Chat"
            if song["video"]
            else "🎧 Audio in Voice Chat"
        )
        await status.edit_text(
            f"🎵 <b>{html.escape(song['title'])}</b>\n"
            f"⏱ {html.escape(str(song['duration']))}\n"
            f"📥 Queue position: {count}\n"
            f"{playback_type}"
        )
    except Exception as exc:
        log.exception("Music play request failed")
        await _edit_status_or_reply(status, message, f"❌ Play request പരാജയപ്പെട്ടു: <code>{html.escape(str(exc)[:250])}</code>")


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



@router.message(Command("radio"))
async def radio_command(message: Message) -> None:
    if message.chat.type not in {"group", "supergroup"}:
        await message.answer("⚠️ Radio group-ൽ മാത്രം ഉപയോഗിക്കാം.")
        return
    argument = (message.text or "").partition(" ")[2].strip().lower()
    if not argument:
        lines = ["📻 <b>GARUDA Kerala Malayalam Radio</b>", "Station തിരഞ്ഞെടുക്കാൻ: <code>/radio station_id</code>", ""]
        lines.extend(f"• <code>{key}</code> — {html.escape(item['name'])}" for key, item in RADIO_STATIONS.items())
        lines.append("\n⏹️ Stop: <code>/radio stop</code> (Admin)")
        await message.reply("\n".join(lines))
        return
    if argument in {"stop", "off"}:
        if not await _admin_only(message):
            return
        try:
            await _service().stop_chat(message.chat.id)
            await message.reply("⏹️ Radio / music playback stopped.")
        except Exception as exc:
            await message.reply(f"❌ Radio stop failed: <code>{html.escape(str(exc)[:180])}</code>")
        return
    station = RADIO_STATIONS.get(argument)
    if station is None:
        await message.reply("❓ Station ID ശരിയല്ല. <code>/radio</code> അയച്ച് list കാണുക.")
        return
    if not await _admin_only(message):
        return
    status = await message.reply(f"📻 <b>{html.escape(station['name'])}</b> connect ചെയ്യുന്നു…")
    try:
        await _service().play_radio(message.chat.id, station["url"], station["name"])
        await status.edit_text(f"📻 <b>{html.escape(station['name'])}</b> ഇപ്പോൾ Voice Chat-ൽ live ആണ്.")
    except Exception as exc:
        log.exception("Radio playback failed")
        await status.edit_text(f"❌ Radio start പരാജയപ്പെട്ടു: <code>{html.escape(str(exc)[:220])}</code>")
