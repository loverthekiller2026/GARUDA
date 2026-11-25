from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton

router = Router(name="private_start")

@router.message(CommandStart())
async def start_handler(message: Message) -> None:
    if message.chat.type != "private":
        return
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🛡 Group Management", callback_data="start:management"),
         InlineKeyboardButton(text="🎵 Music", callback_data="start:music")],
        [InlineKeyboardButton(text="🧠 AI Features", callback_data="start:ai"),
         InlineKeyboardButton(text="🎮 Games", callback_data="start:games")],
        [InlineKeyboardButton(text="📚 Help & Commands", callback_data="start:help"),
         InlineKeyboardButton(text="ℹ️ About GARUDA", callback_data="start:about")],
    ])
    text = (
        "🦅 <b>WELCOME TO GARUDA</b>\n"
        "<i>Beyond Ordinary Group Management.</i>\n\n"
        "Your intelligent assistant for safer, smarter and more engaging Telegram communities.\n\n"
        "🛡 <b>Moderation & Security</b>\n"
        "🎵 <b>Music, Radio & Karaoke</b>\n"
        "🤖 <b>Multilingual AI</b>\n"
        "🗞 <b>News & Social Feeds</b>\n"
        "🎮 <b>Games & Community Tools</b>\n\n"
        "Choose a section below to explore GARUDA."
    )
    await message.answer(text, reply_markup=keyboard)
