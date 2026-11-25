from __future__ import annotations

import logging
from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from . import service as music_runtime

router = Router(name="music")
log = logging.getLogger(__name__)


def _service():
    if music_service is None:
        raise RuntimeError("Music service has not been initialized.")
    return music_service


@router.message(Command("play", "vplay"))
async def play_command(message: Message) -> None:
    if message.chat.type not in {"group", "supergroup"}:
        await message.answer("⚠️ Music commands group-ൽ മാത്രം ഉപയോഗിക്കാം.")
        return
    query = (message.text or "").partition(" ")[2].strip()
    if not query:
        await message.reply("🎧 ഉപയോഗം: /play song name അല്ലെങ്കിൽ YouTube link\n🎬 Video: /vplay song name")
        return
    status = await message.reply("🔎 YouTube-ൽ തിരയുന്നു…")
    try:
        service = _service()
        song = await service.search(query)
        song["video"] = (message.text or "").split(maxsplit=1)[0].split("@")[0].lower() == "/vplay"
        song["requester_id"] = message.from_user.id if message.from_user else None
        song["requester"] = message.from_user.full_name if message.from_user else "Group member"
        count = await service.enqueue(message.chat.id, song)
        await status.edit_text(
            f"🎵 <b>{song['title']}</b>\n"
            f"⏱ {song['duration']}\n"
            f"📥 Queue position: {count}\n"
            f"{'🎬 Video' if song['video'] else '🎧 Audio'}"
        )
    except Exception as exc:
        log.exception("Music play request failed")
        await status.edit_text(f"❌ Play request പരാജയപ്പെട്ടു: <code>{str(exc)[:250]}</code>")


@router.message(Command("pause"))
async def pause_command(message: Message) -> None:
    try:
        await _service().pause(message.chat.id)
        await message.reply("⏸️ Playback paused.")
    except Exception as exc:
        await message.reply(f"❌ Pause failed: <code>{str(exc)[:200]}</code>")


@router.message(Command("resume"))
async def resume_command(message: Message) -> None:
    try:
        await _service().resume(message.chat.id)
        await message.reply("▶️ Playback resumed.")
    except Exception as exc:
        await message.reply(f"❌ Resume failed: <code>{str(exc)[:200]}</code>")


@router.message(Command("skip"))
async def skip_command(message: Message) -> None:
    try:
        await _service().skip(message.chat.id)
        await message.reply("⏭️ Skipped.")
    except Exception as exc:
        await message.reply(f"❌ Skip failed: <code>{str(exc)[:200]}</code>")


@router.message(Command("stop"))
async def stop_command(message: Message) -> None:
    try:
        await _service().stop_chat(message.chat.id)
        await message.reply("⏹️ Playback stopped and queue cleared.")
    except Exception as exc:
        await message.reply(f"❌ Stop failed: <code>{str(exc)[:200]}</code>")


@router.message(Command("queue"))
async def queue_command(message: Message) -> None:
    try:
        await message.reply(_service().queue_text(message.chat.id))
    except Exception as exc:
        await message.reply(f"❌ Queue unavailable: <code>{str(exc)[:200]}</code>")
