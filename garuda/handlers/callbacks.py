from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from .start import build_start_keyboard, build_start_text

router = Router(name="start_callbacks")

BACK = InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text="⬅️ Back to GARUDA dashboard", callback_data="start:home")]
])

SECTIONS = {
    "management": (
        "🛡 <b>GROUP MANAGEMENT</b>\n━━━━━━━━━━━━━━━━━━━━\n"
        "<code>/ban</code> · <code>/unban</code> · <code>/mute</code> · <code>/unmute</code>\n"
        "<code>/kick</code> · <code>/purge</code> · <code>/promote</code> · <code>/demote</code>\n"
        "<code>/warn</code> · <code>/warnings</code> · <code>/resetwarns</code>\n"
        "<code>/gban</code> · <code>/ungban</code> · <code>/gbanlist</code>\n\n"
        "Global bans apply only to groups where GARUDA is present and has permission."
    ),
    "music": (
        "🎵 <b>MUSIC STUDIO</b>\n━━━━━━━━━━━━━━━━━━━━\n"
        "<code>/play song</code> · <code>/vplay song</code>\n"
        "<code>/download song</code> · <code>/karaoke song</code>\n"
        "<code>/radio</code> · <code>/radio thrissur</code>\n"
        "<code>/pause</code> · <code>/resume</code> · <code>/skip</code> · <code>/stop</code> · <code>/queue</code>\n\n"
        "YouTube search + Shruthi API. Karaoke uses approximate FFmpeg vocal reduction, not AI stem separation."
    ),
    "ai": (
        "🧠 <b>AI & SECURITY</b>\n━━━━━━━━━━━━━━━━━━━━\n"
        "Private DM: send GARUDA a text message for a multilingual AI reply.\n"
        "Group: admin runs <code>/chatbot on</code>; then reply to or mention GARUDA.\n"
        "<code>/chatbot off</code> · <code>/chatbot status</code> · <code>/chatreset</code>\n"
        "<code>/antifraud on</code> · <code>/antifraud action warn</code>\n"
        "<code>/trustdomain add example.com</code>\n\n"
        "AI replies require CHATBOT_API_URL, CHATBOT_API_KEY and CHATBOT_MODEL in Railway."
    ),
    "games": (
        "🎮 <b>GARUDA ARCADE</b>\n━━━━━━━━━━━━━━━━━━━━\n"
        "<code>/games</code> — show all games\n"
        "<code>/chess</code> — Chess for two players\n"
        "<code>/ludo</code> — Ludo for 2–4 players\n"
        "<code>/uno</code> — UNO for 2–6 players\n"
        "<code>/cards</code> — Blackjack against the dealer\n\n"
        "Multiplayer games use Telegram buttons. UNO hands are sent privately by DM; start GARUDA first. Chess promotions currently default to Queen."
    ),
    "news": (
        "🗞 <b>KERALA NEWS FEEDS</b>\n━━━━━━━━━━━━━━━━━━━━\n"
        "<code>/news on</code> · <code>/news off</code> · <code>/news list</code>\n"
        "<code>/news add https://.../rss.xml</code>\n"
        "<code>/news remove https://.../rss.xml</code>\n\n"
        "RSS headlines are checked every five minutes. Group admins manage subscriptions."
    ),
    "help": (
        "📚 <b>QUICK HELP</b>\n━━━━━━━━━━━━━━━━━━━━\n"
        "Group admins: use the commands shown in each section.\n"
        "Welcome: <code>/welcome on</code> · <code>/goodbye on</code>\n"
        "Spam filter: <code>/spamfilter on</code> · <code>/addbadword word</code>\n"
        "VC Guard: <code>/vcguard on</code> · <code>/vcguard action warn</code>\n"
        "Inactive: <code>/inactive on</code>\n"
        "Intelligence: <code>/intelligence on</code> · <code>/groupstats</code>\n"
        "Polls: <code>/poll Question | Option A | Option B</code>\n"
        "Tickets: configure support group with <code>/ticketsetup</code>; users open tickets in DM with <code>/ticket message</code>."
    ),
    "about": (
        "ℹ️ <b>ABOUT GARUDA</b>\n━━━━━━━━━━━━━━━━━━━━\n"
        "GARUDA is a Python Telegram Group Manager Bot built for Railway with SQLite storage.\n\n"
        "Implemented modules are being integrated and tested. Games now have interactive Chess, Ludo, UNO and Blackjack sessions; SM Feed requires the user's chosen platforms and official API credentials.\n"
        "Repository: <a href=\"https://github.com/loverthekiller2026/GARUDA\">GARUDA on GitHub</a>"
    ),
}


@router.callback_query(F.data.startswith("start:"))
async def start_menu_callback(callback: CallbackQuery) -> None:
    section = callback.data.split(":", 1)[1]
    await callback.answer()
    message = callback.message
    if not message:
        return

    if section == "home":
        text = build_start_text()
        markup = build_start_keyboard()
        preview = None
    else:
        text = SECTIONS.get(section, "Unknown section.")
        markup = BACK
        preview = False

    # Dashboard buttons may be attached to a photo/video (caption) or to a
    # text message. Calling edit_text on a media message with no text raises
    # Telegram's "there is no text in the message to edit" error.
    if message.text is not None:
        await message.edit_text(
            text,
            reply_markup=markup,
            disable_web_page_preview=preview,
        )
    elif message.caption is not None:
        await message.edit_caption(
            caption=text,
            reply_markup=markup,
        )
    else:
        # A media message without a caption cannot be edited into text.
        # Keep the original media and send the dashboard as a new message.
        await callback.bot.send_message(
            chat_id=message.chat.id,
            text=text,
            reply_markup=markup,
            disable_web_page_preview=preview,
            reply_to_message_id=message.message_id,
        )
