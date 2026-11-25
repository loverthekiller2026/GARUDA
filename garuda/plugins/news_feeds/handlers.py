from __future__ import annotations

import html

from aiogram import Router
from aiogram.enums import ChatMemberStatus
from aiogram.filters import Command
from aiogram.types import Message

from .service import validate_feed_url

router = Router(name="news_feeds")
news_service = None


async def _admin(message: Message) -> bool:
    if not message.from_user or message.chat.type not in {"group", "supergroup"}:
        await message.reply("⚠️ Group admin-മാർക്ക് മാത്രം.")
        return False
    try:
        member = await message.bot.get_chat_member(message.chat.id, message.from_user.id)
    except Exception:
        await message.reply("❌ Admin permission പരിശോധിക്കാനായില്ല.")
        return False
    if member.status not in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}:
        await message.reply("⛔ Group admin ആയിരിക്കണം.")
        return False
    return True


@router.message(Command("news"))
async def news_command(message: Message) -> None:
    if not await _admin(message):
        return
    args = (message.text or "").split(maxsplit=2)
    mode = args[1].lower() if len(args) > 1 else "status"
    chat_id = message.chat.id

    if mode == "on":
        feeds = await news_service.list_feeds(chat_id)
        if not feeds:
            added = await news_service.add_defaults(chat_id)
            if added == 0:
                await message.reply("❌ Default Malayalam RSS feeds add ചെയ്യാനായില്ല. <code>/news add https://...</code> ഉപയോഗിക്കുക.")
                return
        await news_service.set_enabled(chat_id, True)
        await message.reply("📰 News Feeds ON. പുതിയ RSS headlines group-ൽ post ചെയ്യും.")
        return

    if mode == "off":
        await news_service.set_enabled(chat_id, False)
        await message.reply("🔕 News Feeds OFF ചെയ്തു.")
        return

    if mode == "add":
        if len(args) < 3:
            await message.reply("ഉപയോഗം: <code>/news add https://example.com/rss.xml</code>")
            return
        try:
            name = await news_service.add_feed(chat_id, validate_feed_url(args[2]))
            await message.reply(f"✅ RSS feed ചേർത്തു: <b>{html.escape(name)}</b>. ഇനി വരുന്ന പുതിയ posts മാത്രം അയക്കും.")
        except Exception as exc:
            await message.reply(f"❌ Feed add ചെയ്യാനായില്ല: <code>{html.escape(str(exc)[:180])}</code>")
        return

    if mode in {"remove", "del"}:
        if len(args) < 3:
            await message.reply("ഉപയോഗം: <code>/news remove https://example.com/rss.xml</code>")
            return
        try:
            url = validate_feed_url(args[2])
            removed = await news_service.remove_feed(chat_id, url)
            await message.reply("🗑️ Feed remove ചെയ്തു." if removed else "ഈ feed group-ൽ ഇല്ല.")
        except Exception as exc:
            await message.reply(f"❌ URL ശരിയല്ല: <code>{html.escape(str(exc)[:160])}</code>")
        return

    if mode in {"list", "status"}:
        feeds = await news_service.list_feeds(chat_id)
        if not feeds:
            await message.reply("📭 Feeds ഇല്ല. <code>/news on</code> ഉപയോഗിച്ച് default feeds ചേർക്കുക.")
            return
        lines = ["📰 <b>GARUDA News Feeds</b>"]
        for name, url, enabled in feeds:
            lines.append(f"• {'🟢' if enabled else '⚪'} <b>{html.escape(name)}</b>\n<code>{html.escape(url)}</code>")
        lines.append(f"\nFeeds: <b>{len(feeds)}</b> | Poll interval: <b>5 minutes</b>")
        await message.reply("\n".join(lines), disable_web_page_preview=True)
        return

    await message.reply(
        "📰 <b>News Feeds</b>\n"
        "<code>/news on</code> — default Malayalam feeds enable\n"
        "<code>/news off</code> — disable\n"
        "<code>/news add URL</code> — add RSS feed\n"
        "<code>/news remove URL</code> — remove feed\n"
        "<code>/news list</code> — show subscriptions"
    )
