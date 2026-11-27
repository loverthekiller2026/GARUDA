import asyncio
from types import SimpleNamespace

from garuda.database import Database


def test_remote_group_registry_persists_and_can_be_disabled(tmp_path, monkeypatch):
    import aiosqlite
    import garuda.plugins.music.remote as remote

    async def run():
        path = str(tmp_path / "garuda.sqlite3")
        await Database(path).initialize()
        monkeypatch.setattr(remote, "database_path", path)

        await remote._save_remote_group(-100123, "GARUDA Test Group", 5660824579)
        assert await remote._registered_groups() == [(-100123, "GARUDA Test Group")]

        async with aiosqlite.connect(path) as db:
            cursor = await db.execute(
                "SELECT enabled_by FROM remote_control_groups WHERE chat_id=?",
                (-100123,),
            )
            assert (await cursor.fetchone())[0] == 5660824579

        await remote._remove_remote_group(-100123)
        assert await remote._registered_groups() == []

    asyncio.run(run())


def test_remote_keyboard_targets_selected_group():
    from garuda.plugins.music.remote import _remote_keyboard

    service = SimpleNamespace(
        live_streams={},
        current_songs={-100123: {"video": False}},
    )
    keyboard = _remote_keyboard(-100123, service)
    callbacks = [
        button.callback_data
        for row in keyboard.inline_keyboard
        for button in row
    ]

    assert callbacks == [
        "remote:action:play:-100123",
        "remote:action:pause:-100123",
        "remote:action:resume:-100123",
        "remote:action:skip:-100123",
        "remote:action:stop:-100123",
        "remote:action:video:-100123",
        "remote:action:queue:-100123",
        "remote:action:refresh:-100123",
        "remote:home",
    ]
