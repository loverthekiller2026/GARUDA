from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict
from typing import Any

import aiosqlite
from aiogram import Bot
from aiogram.enums import ChatMemberStatus
from pyrogram.raw.functions.channels import GetFullChannel
from pyrogram.raw.functions.messages import GetFullChat
from pyrogram.raw.functions.phone import GetGroupCall, GetGroupParticipants
from pyrogram.raw.types import InputChannel, InputPeerChannel, PeerUser

log = logging.getLogger(__name__)


class VCGuardService:
    """Poll Telegram MTProto call participants and enforce group membership."""

    def __init__(self, bot: Bot, database_path: str, music_service: Any):
        self.bot = bot
        self.database_path = database_path
        self.music_service = music_service
        self._task: asyncio.Task | None = None
        self._checked_at: dict[tuple[int, int], float] = {}
        self._alerted: set[tuple[int, int]] = set()
        self._present: dict[int, set[int]] = defaultdict(set)

    @property
    def client(self):
        return self.music_service.client

    async def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._task = asyncio.create_task(self._run(), name="garuda-vc-guard")
        log.info("VC Guard monitor started.")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _enabled_chats(self) -> list[tuple[int, str]]:
        async with aiosqlite.connect(self.database_path) as db:
            cursor = await db.execute(
                "SELECT chat_id, value FROM plugin_settings "
                "WHERE plugin = 'vc_management' AND setting = 'enabled' AND value = 'true'"
            )
            rows = await cursor.fetchall()
        return [(int(row[0]), str(row[1])) for row in rows]

    async def _setting(self, chat_id: int, key: str, default: str) -> str:
        async with aiosqlite.connect(self.database_path) as db:
            cursor = await db.execute(
                "SELECT value FROM plugin_settings "
                "WHERE chat_id = ? AND plugin = 'vc_management' AND setting = ?",
                (chat_id, key),
            )
            row = await cursor.fetchone()
        return str(row[0]) if row else default

    async def _run(self) -> None:
        while True:
            try:
                client = self.client
                if client and client.is_connected:
                    for chat_id, _ in await self._enabled_chats():
                        try:
                            await self.scan_chat(chat_id)
                        except asyncio.CancelledError:
                            raise
                        except Exception:
                            log.exception("VC Guard scan failed for chat %s", chat_id)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("VC Guard monitor loop failed")
            await asyncio.sleep(8)

    async def _active_call(self, chat_id: int):
        client = self.client
        if not client or not client.is_connected:
            return None
        peer = await client.resolve_peer(chat_id)
        if isinstance(peer, InputPeerChannel):
            full = await client.invoke(\n                GetFullChannel(\n                    channel=InputChannel(channel_id=peer.channel_id, access_hash=peer.access_hash)\n                )\n            )
        else:
            full = await client.invoke(GetFullChat(chat_id=peer.chat_id))
        call = getattr(full.full_chat, "call", None)
        if call is None:
            return None
        result = await client.invoke(GetGroupCall(call=call, limit=100))
        participants = list(result.participants)
        offset = result.participants_next_offset
        while offset and len(participants) < 500:
            page = await client.invoke(
                GetGroupParticipants(
                    call=call,
                    ids=[],
                    sources=[],
                    offset=offset,
                    limit=100,
                )
            )
            participants.extend(page.participants)
            offset = page.next_offset
        return participants

    async def scan_chat(self, chat_id: int) -> None:
        participants = await self._active_call(chat_id)
        if participants is None:
            for user_id in self._present.pop(chat_id, set()):
                key = (chat_id, user_id)
                self._checked_at.pop(key, None)
                self._alerted.discard(key)
            return
        current: set[int] = set()
        now = time.monotonic()
        for participant in participants:
            if getattr(participant, "left", False):
                continue
            peer = getattr(participant, "peer", None)
            if not isinstance(peer, PeerUser):
                continue
            user_id = int(peer.user_id)
            current.add(user_id)
            key = (chat_id, user_id)
            if now - self._checked_at.get(key, 0.0) < 20:
                continue
            self._checked_at[key] = now
            try:
                member = await self.bot.get_chat_member(chat_id, user_id)
            except Exception as exc:
                # An API/network failure is not proof that a person is a non-member.
                log.debug("Could not verify VC participant %s in %s: %s", user_id, chat_id, exc)
                continue

            is_member = member.status not in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}
            if member.status == ChatMemberStatus.RESTRICTED:
                is_member = bool(getattr(member, "is_member", False))
            if is_member:
                self._alerted.discard(key)
                continue
            if key in self._alerted:
                continue

            action = await self._setting(chat_id, "action", "warn")
            if action == "ban":
                try:
                    await self.bot.ban_chat_member(chat_id, user_id)
                    await self.bot.send_message(
                        chat_id,
                        f"🚫 <b>VC Guard</b> — group member അല്ലാത്ത participant-നെ ban ചെയ്തു.\n"
                        f"User ID: <code>{user_id}</code>",
                    )
                except Exception as exc:
                    log.warning("VC Guard could not ban user %s in %s: %s", user_id, chat_id, exc)
                    await self.bot.send_message(
                        chat_id,
                        f"⚠️ <b>VC Guard</b> — unauthorized participant കണ്ടെത്തി; ban ചെയ്യാനായില്ല.\n"
                        f"User ID: <code>{user_id}</code>\n"
                        f"Reason: <code>{str(exc)[:160]}</code>",
                    )
            else:
                await self.bot.send_message(
                    chat_id,
                    f"⚠️ <b>VC Guard</b> — group member അല്ലാത്ത ഒരാൾ Voice Chat-ൽ ഉണ്ട്.\n"
                    f"User ID: <code>{user_id}</code>",
                )
            self._alerted.add(key)

        removed = self._present.get(chat_id, set()) - current
        for user_id in removed:
            key = (chat_id, user_id)
            self._checked_at.pop(key, None)
            self._alerted.discard(key)
        self._present[chat_id] = current
