from types import SimpleNamespace

from garuda.config import Settings
from garuda.handlers.railway_control import _is_owner


def test_railway_commands_are_owner_only():
    settings = Settings(_env_file=None, bot_token="x" * 30, bot_owner_id=123456)
    owner_message = SimpleNamespace(from_user=SimpleNamespace(id=123456))
    other_message = SimpleNamespace(from_user=SimpleNamespace(id=987654))
    anonymous_message = SimpleNamespace(from_user=None)

    assert _is_owner(owner_message, settings)
    assert not _is_owner(other_message, settings)
    assert not _is_owner(anonymous_message, settings)


def test_railway_commands_fail_closed_without_owner_id():
    settings = Settings(_env_file=None, bot_token="x" * 30, bot_owner_id=None)
    message = SimpleNamespace(from_user=SimpleNamespace(id=123456))

    assert not _is_owner(message, settings)
