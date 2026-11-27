from aiogram import Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import Message

from ..config import Settings
from .command_catalog import build_plugin_help_keyboard, build_plugin_help_text

router = Router(name="help_ui")


async def _answer_help(message: Message, text: str, image_url: str | None, *, keyboard=None) -> None:
    if image_url:
        try:
            await message.answer_photo(image_url, caption=text, reply_markup=keyboard)
            return
        except TelegramAPIError:
            # Fall back to text if Telegram cannot fetch the configured image.
            pass
    await message.answer(text, reply_markup=keyboard)


@router.message(Command("help", "commands"))
async def help_handler(message: Message) -> None:
    image_url = Settings().help_image_url if message.chat.type == "private" else None
    await _answer_help(
        message,
        build_plugin_help_text(),
        image_url,
        keyboard=build_plugin_help_keyboard(),
    )


@router.message(Command("about"))
async def about_handler(message: Message) -> None:
    if message.chat.type == "private":
        await message.answer(
            "🦅 <b>GARUDA</b>\n"
            "<i>Telegram Community Management System</i>\n\n"
            "Python · Railway · SQLite\n"
            "A modular toolkit for moderation, safety, music, AI and community operations."
        )
    else:
        await message.reply("🦅 <b>GARUDA</b> — safer, smarter Telegram communities.")
