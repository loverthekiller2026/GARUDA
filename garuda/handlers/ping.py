from aiogram import Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import Message

from ..config import Settings

router = Router(name="ping_ui")


@router.message(Command("ping"))
async def ping_handler(message: Message) -> None:
    image_url = Settings().ping_image_url
    if image_url:
        try:
            await message.answer_photo(image_url, caption="🏓 <b>Pong!</b> GARUDA is online.")
            return
        except TelegramAPIError:
            # Keep the command usable when the configured image URL is invalid.
            pass
    await message.answer("🏓 <b>Pong!</b> GARUDA is online.")
