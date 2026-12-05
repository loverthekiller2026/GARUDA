import asyncio

from aiogram import Dispatcher

from garuda.database import Database
from garuda.plugins.registry import register_plugins, PLUGIN_CATALOG


def test_runtime_imports_all_plugin_routers():
    # Importing the runtime module imports every registered feature router.
    import garuda.__main__ as runtime

    assert runtime.start_router.name == "private_start"
    assert runtime.help_router.name == "help_ui"
    assert runtime.ping_router.name == "ping_ui"
    assert runtime.railway_control_router.name == "railway_control"
    assert runtime.management_router.name == "management"
    assert runtime.music_router.name == "music"
    assert runtime.remote_music_router.name == "remote_music"
    assert runtime.vc_management_router.name == "vc_management"
    assert runtime.chatbot_router.name == "chatbot"
    assert runtime.sm_feed_router.name == "sm_feed"
    assert runtime.spam_words_router.name == "spam_words"
    assert runtime.inactive_members_router.name == "inactive_members"
    assert runtime.games_router.name == "games"
    assert runtime.welcome_goodbye_router.name == "welcome_goodbye"
    assert runtime.group_intelligence_router.name == "group_intelligence"
    assert runtime.anti_fraud_router.name == "anti_fraud"
    assert runtime.smart_poll_router.name == "smart_poll"
    assert runtime.help_desk_router.name == "help_desk"
    assert runtime.join_safety_router.name == "join_safety"
    assert runtime.group_security_router.name == "group_security"


def test_plugin_catalog_has_unique_keys_and_registry_exposes_catalog():
    dispatcher = Dispatcher()
    register_plugins(dispatcher)
    assert len(PLUGIN_CATALOG) == 16
    assert len({item.key for item in PLUGIN_CATALOG}) == 15
    assert dispatcher["plugin_catalog"] == PLUGIN_CATALOG


def test_database_initializes_all_plugin_tables(tmp_path):
    async def run():
        path = str(tmp_path / "garuda.sqlite3")
        await Database(path).initialize()
        import aiosqlite

        async with aiosqlite.connect(path) as db:
            cursor = await db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
            names = {row[0] for row in await cursor.fetchall()}

        expected = {
            "groups", "user_warnings", "global_bans", "global_ban_applied", "fraud_events",
            "chatbot_messages", "member_activity",
            "help_tickets", "help_ticket_messages", "smart_polls",
            "smart_poll_results", "blocked_words", "game_sessions",
            "sm_feed_sources", "plugin_settings", "group_daily_stats", "remote_control_groups", "join_safety_settings",
            "group_security_messages", "group_security_joins", "group_security_captchas", "group_security_locks",
        }
        assert expected <= names

    asyncio.run(run())
