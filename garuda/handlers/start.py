from aiogram import Router
from aiogram.dispatcher.event.bases import UNHANDLED
from aiogram.filters import CommandStart
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton

router = Router(name="private_start")


def build_start_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🛡 Management", callback_data="start:management"),
            InlineKeyboardButton(text="🎵 Music", callback_data="start:music"),
        ],
        [
            InlineKeyboardButton(text="🧠 AI & Security", callback_data="start:ai"),
            InlineKeyboardButton(text="🗞 News", callback_data="start:news"),
        ],
        [
            InlineKeyboardButton(text="🎮 Games", callback_data="start:games"),
            InlineKeyboardButton(text="📚 Help", callback_data="start:help"),
        ],
        [InlineKeyboardButton(text="ℹ️ About GARUDA", callback_data="start:about")],
    ])


def build_start_text() -> str:
    return (
        "🦅 <b>GARUDA CONTROL CENTRE</b>\n"
        "<i>Your community. Safer, smarter, together.</i>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "Welcome to your private GARUDA dashboard.\n\n"
        "🛡 <b>Moderation</b>  ·  🎵 <b>Music & Radio</b>\n"
        "🧠 <b>AI Companion</b>  ·  🕵️ <b>Anti-Fraud</b>\n"
        "🗞 <b>Kerala News</b>  ·  🎫 <b>Help Desk</b>\n\n"
        "Choose a section to see its commands and setup.\n"
        "<i>Some modules still require setup or are under development.</i>"
    )


@router.message(CommandStart())
async def start_handler(message: Message) -> None:
    if message.chat.type != "private":
        return UNHANDLED
    await message.answer(build_start_text(), reply_markup=build_start_keyboard())
