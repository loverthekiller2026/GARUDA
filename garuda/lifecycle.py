from __future__ import annotations

import html
import logging
import os

import aiosqlite
from aiogram import Bot

from .config import Settings

log = logging.getLogger(__name__)


def _deployment_label() -> str:
    value = (
        os.getenv("RAILWAY_GIT_COMMIT_SHA")
        or os.getenv("RAILWAY_DEPLOYMENT_ID")
        or os.getenv("GITHUB_SHA")
        or "not available"
    )
    return html.escape(value[:80])


async def notify_startup(bot: Bot, settings: Settings, plugin_count: int) -> None:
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

    message = (
        "🦅 <b>GARUDA BOT ONLINE</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"Database: <b>{database_status}</b>\n"
        f"Plugin routers loaded: <b>{int(plugin_count)}</b>\n"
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
