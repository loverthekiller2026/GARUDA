from __future__ import annotations

import html
import logging
import os
import time
from datetime import datetime, timezone

import aiosqlite
from aiogram import Bot

from .config import Settings

log = logging.getLogger(__name__)
PROCESS_STARTED_AT = time.monotonic()


def _deployment_label() -> str:
    value = (
        os.getenv("RAILWAY_GIT_COMMIT_SHA")
        or os.getenv("RAILWAY_DEPLOYMENT_ID")
        or os.getenv("GITHUB_SHA")
        or "not available"
    )
    return html.escape(value[:80])


def _format_uptime(started_at: float | None = None, now: float | None = None) -> str:
    """Format elapsed process time without depending on wall-clock changes."""
    elapsed = max(0, int((now if now is not None else time.monotonic())
                         - (started_at if started_at is not None else PROCESS_STARTED_AT)))
    if elapsed < 60:
        return "less than 1 minute"
    minutes, seconds = divmod(elapsed, 60)
    if minutes < 60:
        return f"{minutes}m {seconds}s"
    hours, minutes = divmod(minutes, 60)
    if hours < 24:
        return f"{hours}h {minutes}m"
    days, hours = divmod(hours, 24)
    return f"{days}d {hours}h"


async def notify_startup(
    bot: Bot,
    settings: Settings,
    plugin_count: int,
    *,
    process_started_at: float | None = None,
) -> None:
    """Post a best-effort startup health summary to the configured support group."""
    if settings.support_group_id is None:
        log.info("Lifecycle notifications skipped: SUPPORT_GROUP_ID is not configured.")
        return

    database_status = "OK"
    try:
        async with aiosqlite.connect(settings.database_path) as db:
            await db.execute("SELECT 1")
    except Exception:
        database_status = "FAILED"
        log.exception("Lifecycle database startup check failed")

    started_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    uptime = _format_uptime(process_started_at)
    message = (
        "🦅 <b>GARUDA BOT ONLINE</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"Database: <b>{database_status}</b>\n"
        f"Plugin loading: <b>OK</b>\n"
        f"Routers registered: <b>{int(plugin_count)}</b>\n"
        f"Process uptime: <b>{uptime}</b>\n"
        f"Started at: <code>{started_at}</code>\n"
        f"Build / deployment: <code>{_deployment_label()}</code>\n"
        "Status: <b>Startup completed</b>"
    )
    try:
        await bot.send_message(settings.support_group_id, message)
    except Exception:
        log.exception("Could not send GARUDA startup notice to support group")


async def notify_restarting(bot: Bot, settings: Settings) -> None:
    """Send a restart notice before a bot-triggered Railway restart."""
    if settings.support_group_id is None:
        return
    try:
        await bot.send_message(
            settings.support_group_id,
            "🔄 <b>GARUDA RESTARTING</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "An owner-requested Railway restart has been initiated. "
            "GARUDA will report ONLINE after startup completes.",
        )
    except Exception:
        log.exception("Could not send GARUDA restarting notice to support group")
