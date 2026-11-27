from __future__ import annotations

import asyncio
import logging
import sys
from typing import Any


class TelegramLogHandler(logging.Handler):
    """Forward formatted application logs to a Telegram group without blocking emit()."""

    def __init__(self, bot: Any, chat_id: int, bot_token: str, max_queue_size: int = 500) -> None:
        super().__init__()
        self.bot = bot
        self.chat_id = chat_id
        self.bot_token = bot_token
        # Only explicitly emitted moderation/start/group-join activity reaches Telegram.
        self.addFilter(lambda record: record.name == "garuda.activity")
        self.queue: asyncio.Queue[str | None] = asyncio.Queue(maxsize=max_queue_size)
        self.worker: asyncio.Task[None] | None = None

    def start(self) -> None:
        if self.worker is None:
            self.worker = asyncio.get_running_loop().create_task(self._send_loop())

    def emit(self, record: logging.LogRecord) -> None:
        try:
            message = self.format(record)
            if self.bot_token:
                message = message.replace(self.bot_token, "[REDACTED_BOT_TOKEN]")
            # Telegram messages have a 4096-character limit; keep a safety margin.
            chunks = [message[i:i + 3900] for i in range(0, len(message), 3900)] or [""]
            loop = self.worker.get_loop() if self.worker is not None else None
            if loop is None or loop.is_closed():
                return
            for chunk in chunks:
                loop.call_soon_threadsafe(self._enqueue, chunk)
        except Exception:
            self.handleError(record)

    def _enqueue(self, message: str) -> None:
        try:
            self.queue.put_nowait(message)
        except asyncio.QueueFull:
            # Never let Telegram log delivery slow down or crash the bot.
            pass

    async def _send_loop(self) -> None:
        while True:
            message = await self.queue.get()
            try:
                if message is None:
                    return
                await self.bot.send_message(
                    chat_id=self.chat_id,
                    text=message,
                    parse_mode=None,
                    disable_web_page_preview=True,
                )
            except Exception as exc:
                # Do not log through logging here: that would recursively enqueue itself.
                print(f"[TELEGRAM_LOG_HANDLER] delivery failed: {exc!r}", file=sys.stderr)
            finally:
                self.queue.task_done()

    async def stop(self) -> None:
        if self.worker is None:
            return
        await self.queue.join()
        await self.queue.put(None)
        await self.worker
        self.worker = None
