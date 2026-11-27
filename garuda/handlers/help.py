from aiogram import Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import Message

from ..config import Settings
from .start import build_start_keyboard, build_start_text
from .command_catalog import build_command_catalog_text

router = Router(name="help_ui")


async def _answer_help(message: Message, text: str, image_url: str | None, *, keyboard=None, reply=False) -> None:
    if image_url:
        try:
            if reply:
                await message.reply_photo(image_url, caption=text, reply_markup=keyboard)
            else:
                await message.answer_photo(image_url, caption=text, reply_markup=keyboard)
            return
        except TelegramAPIError:
            # Fall back to text if Telegram cannot fetch the configured image.
            pass
    if reply:
        await message.reply(text, reply_markup=keyboard)
    else:
        await message.answer(text, reply_markup=keyboard)


@router.message(Command("help", "commands"))
async def help_handler(message: Message) -> None:
    image_url = Settings().help_image_url
    if message.chat.type == "private":
        await _answer_help(
            message,
            "📚 <b>GARUDA PRIVATE HELP</b>\\n"
            "━━━━━━━━━━━━━━━━━━━━\\n"
            "Here is the complete command list, grouped by plugin.\\n\\n"
            "For group moderation, add GARUDA to your group and promote it with the permissions each feature needs.",
            image_url,
            keyboard=build_start_keyboard(),
        )
    await message.answer(build_command_catalog_text(), disable_web_page_preview=True)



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
