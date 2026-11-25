import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from .config import Settings
from .database import Database
from .handlers.start import router as start_router
from .handlers.callbacks import router as callbacks_router
from .plugins.registry import register_plugins
from .plugins.management.handlers import router as management_router
from .plugins.music import router as music_router
from .plugins.music import service as music_runtime
from .plugins.music.service import MusicService


async def main() -> None:
    settings = Settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    await Database(settings.database_path).initialize()
    bot = Bot(settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dispatcher = Dispatcher()
    dispatcher.include_router(start_router)
    dispatcher.include_router(callbacks_router)
    dispatcher.include_router(management_router)
    dispatcher.include_router(music_router)
    register_plugins(dispatcher)

    music_runtime.music_service = MusicService(settings)

    async def on_startup() -> None:
        await music_runtime.music_service.start()

    async def on_shutdown() -> None:
        await music_runtime.music_service.stop()

    dispatcher.startup.register(on_startup)
    dispatcher.shutdown.register(on_shutdown)
    try:
        await dispatcher.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
