import asyncio

from garuda.config import Settings
from garuda.lifecycle import (
    _format_uptime,
    notify_restarting,
    notify_startup,
)


class FakeBot:
    def __init__(self):
        self.messages = []

    async def send_message(self, chat_id, text):
        self.messages.append((chat_id, text))


def test_uptime_formatting_uses_elapsed_monotonic_time():
    assert _format_uptime(10, 35) == "less than 1 minute"
    assert _format_uptime(10, 130) == "2m 0s"
    assert _format_uptime(10, 3670) == "1h 1m"
    assert _format_uptime(100, 90) == "less than 1 minute"


def test_startup_notice_reports_database_router_count_and_uptime(tmp_path):
    async def run():
        bot = FakeBot()
        settings = Settings(
            _env_file=None,
            bot_token="x" * 30,
            database_path=str(tmp_path / "garuda.sqlite3"),
            support_group_id=-100123456789,
        )
        await notify_startup(bot, settings, 20, process_started_at=100)
        assert len(bot.messages) == 1
        chat_id, message = bot.messages[0]
        assert chat_id == -100123456789
        assert "GARUDA BOT ONLINE" in message
        assert "Database: <b>OK</b>" in message
        assert "Plugin loading: <b>OK</b>" in message
        assert "Routers registered: <b>20</b>" in message
        assert "Process uptime:" in message
        assert "Started at:" in message
        assert "Build / deployment:" in message

    asyncio.run(run())


def test_startup_notice_reports_database_failure(tmp_path):
    async def run():
        bot = FakeBot()
        settings = Settings(
            _env_file=None,
            bot_token="x" * 30,
            database_path=str(tmp_path / "missing" / "garuda.sqlite3"),
            support_group_id=-100123456789,
        )
        await notify_startup(bot, settings, 1)
        assert "Database: <b>FAILED</b>" in bot.messages[0][1]

    asyncio.run(run())


def test_lifecycle_notice_is_skipped_without_support_group():
    async def run():
        bot = FakeBot()
        settings = Settings(_env_file=None, bot_token="x" * 30)
        await notify_startup(bot, settings, 20)
        await notify_restarting(bot, settings)
        assert bot.messages == []

    asyncio.run(run())


def test_restarting_notice_is_sent_to_support_group():
    async def run():
        bot = FakeBot()
        settings = Settings(
            _env_file=None,
            bot_token="x" * 30,
            support_group_id=-100987654321,
        )
        await notify_restarting(bot, settings)
        assert len(bot.messages) == 1
        assert bot.messages[0][0] == -100987654321
        assert "GARUDA RESTARTING" in bot.messages[0][1]

    asyncio.run(run())
