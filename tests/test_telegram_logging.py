import logging

from garuda.telegram_logging import TelegramLogHandler


class _Bot:
    async def send_message(self, **kwargs):
        pass


def test_telegram_log_handler_only_accepts_activity_records():
    handler = TelegramLogHandler(_Bot(), -1001234567890, "test-token")
    activity = logging.makeLogRecord({"name": "garuda.activity", "msg": "BAN"})
    ordinary = logging.makeLogRecord({"name": "garuda.plugins.music", "msg": "track started"})

    assert handler.filter(activity)
    assert not handler.filter(ordinary)
