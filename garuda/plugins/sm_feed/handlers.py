from __future__ import annotations
import html
from aiogram import Router
from aiogram.enums import ChatMemberStatus
from aiogram.filters import Command
from aiogram.types import Message
from .service import SMFeedService

router = Router(name="sm_feed")
sm_feed_service: SMFeedService | None = None

async def _admin(message: Message) -> bool:
    if not message.from_user or message.chat.type not in {"group","supergroup"}:
        await message.reply("⚠️ Group admin-മാർക്ക് മാത്രം.")
        return False
    try: member = await message.bot.get_chat_member(message.chat.id,message.from_user.id)
    except Exception:
        await message.reply("❌ Admin permission പരിശോധിക്കാനായില്ല.")
        return False
    if member.status not in {ChatMemberStatus.ADMINISTRATOR,ChatMemberStatus.CREATOR}:
        await message.reply("⛔ Group admin ആയിരിക്കണം.")
        return False
    return True

@router.message(Command("smfeed"))
async def smfeed_command(message: Message):
    if not await _admin(message): return
    if sm_feed_service is None:
        await message.reply("❌ SM Feed service പ്രവർത്തിക്കുന്നില്ല.")
        return
    args = (message.text or "").split(maxsplit=3)
    mode = args[1].lower() if len(args)>1 else "help"
    chat_id = message.chat.id
    if mode == "add":
        if len(args)!=4:
            await message.reply("ഉപയോഗം: <code>/smfeed add youtube UC_CHANNEL_ID</code>\nInstagram/Facebook-ന് numeric ID നൽകുക.")
            return
        platform, source_id = args[2].lower(), args[3]
        try:
            await sm_feed_service.add_source(chat_id,platform,source_id)
            await message.reply(f"✅ <b>{html.escape(platform.title())}</b> source ചേർത്തു. ഇനി വരുന്ന posts മാത്രം group-ൽ വരും.")
        except Exception as exc:
            await message.reply(f"❌ Source ചേർക്കാനായില്ല: <code>{html.escape(str(exc)[:220])}</code>")
        return
    if mode in {"remove","del"}:
        if len(args)!=4:
            await message.reply("ഉപയോഗം: <code>/smfeed remove PLATFORM ID</code>")
            return
        try:
            platform=args[2].lower()
            source_id=sm_feed_service.validate_source(platform,args[3])
            removed=await sm_feed_service.remove_source(chat_id,platform,source_id)
            await message.reply("🗑️ Source remove ചെയ്തു." if removed else "ഈ source group-ൽ ഇല്ല.")
        except Exception as exc:
            await message.reply(f"❌ <code>{html.escape(str(exc)[:180])}</code>")
        return
    if mode == "on":
        await sm_feed_service.set_enabled(chat_id,True)
        await message.reply("🟢 SM Feed ON.")
        return
    if mode == "off":
        await sm_feed_service.set_enabled(chat_id,False)
        await message.reply("🔕 SM Feed OFF.")
        return
    if mode in {"list","status"}:
        rows=await sm_feed_service.list_sources(chat_id)
        if not rows:
            await message.reply("📭 Sources ഇല്ല. <code>/smfeed add youtube UC...</code> ഉപയോഗിക്കുക.")
            return
        lines=["🦅 <b>GARUDA SM FEED</b>"]
        for platform,source_id,enabled in rows:
            lines.append(f"• {'🟢' if enabled else '⚪'} <b>{html.escape(platform.title())}</b> — <code>{html.escape(source_id)}</code>")
        lines.append("\nPoll interval: 90 seconds")
        await message.reply("\n".join(lines))
        return
    await message.reply(
        "🦅 <b>GARUDA SM FEED</b>\n"
        "<code>/smfeed add youtube UC_CHANNEL_ID</code>\n"
        "<code>/smfeed add instagram IG_USER_ID</code>\n"
        "<code>/smfeed add facebook PAGE_ID</code>\n"
        "<code>/smfeed remove PLATFORM ID</code>\n"
        "<code>/smfeed list</code> · <code>/smfeed on</code> · <code>/smfeed off</code>\n\n"
        "Official APIs only. Instagram-ന് Professional (Business/Creator) account വേണം."
    )
