from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from .start import build_start_keyboard, build_start_text
from .command_catalog import (
    build_plugin_help_keyboard,
    build_plugin_help_text,
    build_plugin_detail,
    build_plugin_back_keyboard,
    build_music_menu_text,
    build_music_menu_keyboard,
    build_music_category,
    build_music_category_keyboard,
)

router = Router(name="start_callbacks")

async def _edit_help_message(message, text: str, reply_markup) -> None:
    # Dashboard/help may be a photo with a caption; plugin details can exceed
    # Telegram's caption limit, so replace that photo with a normal text message.
    if message.photo:
        if len(text) <= 1024:
            await message.edit_caption(caption=text, reply_markup=reply_markup)
        else:
            await message.delete()
            await message.answer(text, reply_markup=reply_markup, disable_web_page_preview=True)
    else:
        await message.edit_text(text, reply_markup=reply_markup, disable_web_page_preview=True)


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
    "about": (
        "ℹ️ <b>ABOUT GARUDA</b>\n━━━━━━━━━━━━━━━━━━━━\n"
        "GARUDA is a Python Telegram Group Manager Bot built for Railway with SQLite storage.\n\n"
        "Repository: <a href=\"https://github.com/loverthekiller2026/GARUDA\">GARUDA on GitHub</a>"
    ),
}


@router.callback_query(F.data.startswith("help:"))
async def plugin_help_callback(callback: CallbackQuery) -> None:
    if not callback.message or not callback.data:
        await callback.answer()
        return
    action = callback.data.split(":", 2)
    if len(action) == 2 and action[1] == "home":
        await _edit_help_message(
            callback.message, build_plugin_help_text(), build_plugin_help_keyboard()
        )
        await callback.answer()
        return
    if len(action) == 3 and action[1] == "plugin":
        if action[2] == "music":
            await _edit_help_message(
                callback.message, build_music_menu_text(), build_music_menu_keyboard()
            )
            await callback.answer()
            return
        detail = build_plugin_detail(action[2])
        if detail is None:
            await callback.answer("Unknown plugin.", show_alert=True)
            return
        await _edit_help_message(
            callback.message, detail, build_plugin_back_keyboard()
        )
        await callback.answer()
        return
    if len(action) == 3 and action[1] == "music":
        detail = build_music_category(action[2])
        if detail is None:
            await callback.answer("Unknown music section.", show_alert=True)
            return
        await _edit_help_message(
            callback.message, detail, build_music_category_keyboard()
        )
        await callback.answer()
        return
    await callback.answer()


@router.callback_query(F.data.startswith("start:"))
async def start_menu_callback(callback: CallbackQuery) -> None:
    section = callback.data.split(":", 1)[1]
    await callback.answer()
    if not callback.message:
        return
    if section == "home":
        await _edit_help_message(callback.message, build_start_text(), build_start_keyboard())
        return
    if section == "help":
        await _edit_help_message(
            callback.message, build_plugin_help_text(), build_plugin_help_keyboard()
        )
        return
    await _edit_help_message(
        callback.message, SECTIONS.get(section, "Unknown section."), BACK
    )
