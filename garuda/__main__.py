import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from .config import Settings
from .telegram_logging import TelegramLogHandler
from .lifecycle import notify_startup
from .database import Database
from .handlers.start import router as start_router
from .handlers.callbacks import router as callbacks_router
from .handlers.help import router as help_router
from .handlers.ping import router as ping_router
from .handlers.railway_control import router as railway_control_router
from .handlers.railway_trial import router as railway_trial_router
from .plugins.registry import register_plugins
from .plugins.management.handlers import router as management_router
from .plugins.music import router as music_router
from .plugins.music.remote import router as remote_music_router
from .plugins.music import remote as remote_music_handlers
from .plugins.music import service as music_runtime
from .plugins.music.service import MusicService
from .plugins.vc_management import router as vc_management_router, VCGuardService
from .plugins.vc_management import handlers as vc_management_handlers
from .plugins.group_security import router as group_security_router
from .plugins.group_security import handlers as group_security_handlers
from .plugins.spam_words import router as spam_words_router
from .plugins.spam_words import handlers as spam_words_handlers
from .plugins.welcome_goodbye import router as welcome_goodbye_router
from .plugins.welcome_goodbye import handlers as welcome_goodbye_handlers
from .plugins.smart_poll import router as smart_poll_router
from .plugins.smart_poll import handlers as smart_poll_handlers
from .plugins.help_desk import router as help_desk_router
from .plugins.help_desk import handlers as help_desk_handlers
from .plugins.inactive_members import router as inactive_members_router, InactiveMemberService
from .plugins.inactive_members import handlers as inactive_members_handlers
from .plugins.chatbot import router as chatbot_router, ChatbotService
from .plugins.chatbot import handlers as chatbot_handlers
from .plugins.group_intelligence import router as group_intelligence_router
from .plugins.group_intelligence import handlers as group_intelligence_handlers
from .plugins.anti_fraud import router as anti_fraud_router, FraudDetector
from .plugins.anti_fraud import handlers as anti_fraud_handlers
from .plugins.management import handlers as management_handlers
from .plugins.management.global_bans import router as global_bans_router
from .plugins.management import global_bans as global_bans_handlers
from .plugins.games import router as games_router
from .plugins.games import handlers as games_handlers
from .plugins.sm_feed import router as sm_feed_router
from .plugins.sm_feed import handlers as sm_feed_handlers
from .plugins.sm_feed import SMFeedService
from .plugins.join_safety import router as join_safety_router
from .plugins.join_safety import handlers as join_safety_handlers
from .plugins.join_safety.service import ProfileImageModerator
from .plugins.complaint_applications import router as complaint_applications_router
from .plugins.complaint_applications import handlers as complaint_applications_handlers


async def main() -> None:
    settings = Settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    await Database(settings.database_path).initialize()
    bot = Bot(settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    telegram_log_handler = None
    if settings.log_group_id is not None:
        telegram_log_handler = TelegramLogHandler(bot, settings.log_group_id, settings.bot_token)
        logging.getLogger().addHandler(telegram_log_handler)
        telegram_log_handler.start()
        logging.getLogger(__name__).info("Telegram log forwarding enabled for configured log group.")
    dispatcher = Dispatcher()
    dispatcher.include_router(start_router)
    dispatcher.include_router(callbacks_router)
    dispatcher.include_router(help_router)
    dispatcher.include_router(ping_router)
    dispatcher.include_router(railway_control_router)
    dispatcher.include_router(railway_trial_router)
    dispatcher.include_router(management_router)
    dispatcher.include_router(remote_music_router)
    dispatcher.include_router(music_router)
    dispatcher.include_router(vc_management_router)
    dispatcher.include_router(group_security_router)
    dispatcher.include_router(spam_words_router)
    dispatcher.include_router(welcome_goodbye_router)
    dispatcher.include_router(smart_poll_router)
    dispatcher.include_router(help_desk_router)
    dispatcher.include_router(inactive_members_router)
    dispatcher.include_router(chatbot_router)
    dispatcher.include_router(group_intelligence_router)
    dispatcher.include_router(anti_fraud_router)
    dispatcher.include_router(global_bans_router)
    dispatcher.include_router(games_router)
    dispatcher.include_router(sm_feed_router)
    dispatcher.include_router(join_safety_router)
    dispatcher.include_router(complaint_applications_router)
    register_plugins(dispatcher)

    music_runtime.music_service = MusicService(settings)
    remote_music_handlers.database_path = settings.database_path
    vc_guard_service = VCGuardService(bot, settings.database_path, music_runtime.music_service)
    vc_management_handlers.vc_guard_service = vc_guard_service
    group_security_handlers.database_path = settings.database_path
    spam_words_handlers.database_path = settings.database_path
    welcome_goodbye_handlers.database_path = settings.database_path
    smart_poll_handlers.database_path = settings.database_path
    help_desk_handlers.database_path = settings.database_path
    help_desk_handlers.bot_owner_id = settings.bot_owner_id
    inactive_service = InactiveMemberService(bot, settings.database_path)
    inactive_members_handlers.database_path = settings.database_path
    inactive_members_handlers.inactive_service = inactive_service
    chatbot_handlers.chatbot_service = ChatbotService(settings, settings.database_path)
    group_intelligence_handlers.database_path = settings.database_path
    anti_fraud_handlers.database_path = settings.database_path
    anti_fraud_handlers.fraud_detector = FraudDetector(settings)
    management_handlers.database_path = settings.database_path
    global_bans_handlers.database_path = settings.database_path
    games_handlers.database_path = settings.database_path
    sm_feed_service = SMFeedService(bot, settings.database_path, settings)
    sm_feed_handlers.sm_feed_service = sm_feed_service
    join_safety_handlers.database_path = settings.database_path
    complaint_applications_handlers.database_path = settings.database_path
    complaint_applications_handlers.support_channel_url = settings.support_channel_url
    join_safety_handlers.image_moderator = ProfileImageModerator(
        settings.profile_safety_api_url,
        settings.profile_safety_api_key,
        settings.profile_safety_model,
    )

    async def on_startup() -> None:
        try:
            await music_runtime.music_service.start()
        except Exception:
            logging.exception("Music/MTProto client startup failed; bot polling will continue.")
        await vc_guard_service.start()
        group_security_handlers.start_security_worker(bot)
        await inactive_service.start()
        await sm_feed_service.start()
        await notify_startup(bot, settings, len(dispatcher.sub_routers))

    async def on_shutdown() -> None:
        await sm_feed_service.stop()
        await group_security_handlers.stop_security_worker()
        await inactive_service.stop()
        await vc_guard_service.stop()
        await music_runtime.music_service.stop()

    dispatcher.startup.register(on_startup)
    dispatcher.shutdown.register(on_shutdown)
    try:
        await dispatcher.start_polling(bot)
    finally:
        if telegram_log_handler is not None:
            logging.getLogger().removeHandler(telegram_log_handler)
            await telegram_log_handler.stop()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
