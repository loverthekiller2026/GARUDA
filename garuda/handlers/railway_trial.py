from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from ..config import Settings
from .railway_control import _is_owner

router = Router(name="railway_trial")
IST = ZoneInfo("Asia/Kolkata")


def build_trial_status(expiry_value: str | None, now: datetime | None = None) -> str:
    """Format the configured Railway trial expiry date in India Standard Time.

    RAILWAY_TRIAL_END_DATE is an ISO date (YYYY-MM-DD). The trial is treated
    as active through the end of that date in Asia/Kolkata.
    """
    if not expiry_value or not expiry_value.strip():
        return (
            "⚙️ <b>Railway Trial Date Not Configured</b>\\n\\n"
            "Railway Dashboard-ൽ കാണുന്ന അവസാന തീയതി എടുത്ത് Railway Variables-ൽ "
            "<code>RAILWAY_TRIAL_END_DATE</code> എന്ന variable ആയി "
            "<code>YYYY-MM-DD</code> format-ൽ ചേർക്കുക.\\n"
            "ഉദാഹരണം: <code>2027-01-31</code> (ഇത് format ഉദാഹരണം മാത്രം; നിങ്ങളുടെ യഥാർത്ഥ തീയതി നൽകുക)."
        )

    try:
        expiry_date = date.fromisoformat(expiry_value.strip())
    except ValueError:
        return (
            "❌ <b>Trial expiry date format തെറ്റാണ്.</b>\\n"
            "<code>RAILWAY_TRIAL_END_DATE</code> value <code>YYYY-MM-DD</code> ആയിരിക്കണം."
        )

    expiry = datetime.combine(expiry_date + timedelta(days=1), time.min, tzinfo=IST)
    expiry -= timedelta(seconds=1)
    current = now or datetime.now(IST)
    if current.tzinfo is None:
        current = current.replace(tzinfo=IST)
    else:
        current = current.astimezone(IST)

    seconds = int((expiry - current).total_seconds())
    heading = "🚀 <b>RAILWAY FREE TRIAL STATUS</b>"
    if seconds < 0:
        return (
            f"{heading}\\n━━━━━━━━━━━━━━━━━━━━\\n"
            f"🔴 <b>Trial Expired</b>\\n"
            f"📅 അവസാന തീയതി: <code>{expiry_date.isoformat()}</code> (IST)"
        )

    days, remainder = divmod(seconds, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, secs = divmod(remainder, 60)
    return (
        f"{heading}\\n━━━━━━━━━━━━━━━━━━━━\\n"
        f"🟢 <b>Trial Active</b>\\n"
        f"⏳ ബാക്കി സമയം: <b>{days} ദിവസം {hours} മണിക്കൂർ {minutes} മിനിറ്റ്</b>\\n"
        f"📅 അവസാന തീയതി: <code>{expiry_date.isoformat()}</code> (IST)"
    )


@router.message(Command("railway"))
async def railway_trial_command(message: Message) -> None:
    settings = Settings()
    if not _is_owner(message, settings):
        await message.reply("⛔ ഈ command GARUDA owner-ന് മാത്രം ഉപയോഗിക്കാം.")
        return
    await message.answer(build_trial_status(settings.railway_trial_end_date))
