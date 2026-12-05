import asyncio
from types import SimpleNamespace

from garuda.database import Database
from garuda.plugins.join_safety import handlers


class FakeBot:
    def __init__(self, events):
        self.events = events

    async def send_message(self, chat_id, text):
        self.events.append(("send", chat_id, text))


class FakeModerator:
    configured = True

    async def assess(self, image_bytes):
        return SimpleNamespace(
            available=True,
            adult_content=False,
            human_face_present=True,
            confidence=0.95,
        )


def test_face_privacy_notice_is_sent_before_join_request_approval(tmp_path, monkeypatch):
    async def run():
        db_path = str(tmp_path / "garuda.sqlite3")
        await Database(db_path).initialize()
        async with __import__("aiosqlite").connect(db_path) as db:
            await db.execute(
                "INSERT INTO join_safety_settings(chat_id, enabled) VALUES(?, 1)",
                (-100123,),
            )
            await db.commit()

        events = []
        bot = FakeBot(events)
        request = SimpleNamespace(
            chat=SimpleNamespace(id=-100123),
            bot=bot,
            from_user=SimpleNamespace(
                id=555,
                first_name="Anjali",
                last_name="Menon",
                username="anjali_m",
            ),
            user_chat_id=777,
        )

        async def approve():
            events.append(("approve",))

        async def decline():
            events.append(("decline",))

        request.approve = approve
        request.decline = decline
        monkeypatch.setattr(handlers, "database_path", db_path)
        monkeypatch.setattr(handlers, "image_moderator", FakeModerator())

        async def fake_profile_image(_bot, _user_id):
            return b"test-image"

        monkeypatch.setattr(handlers, "_get_profile_image", fake_profile_image)
        await handlers.screen_join_request(request)

        assert [event[0] for event in events] == ["send", "approve"]
        assert events[0][1] == 777
        assert "visible human face" in events[0][2]

    asyncio.run(run())


def test_explicit_profile_text_declines_join_request(tmp_path, monkeypatch):
    async def run():
        db_path = str(tmp_path / "garuda.sqlite3")
        await Database(db_path).initialize()
        async with __import__("aiosqlite").connect(db_path) as db:
            await db.execute(
                "INSERT INTO join_safety_settings(chat_id, enabled) VALUES(?, 1)",
                (-100123,),
            )
            await db.commit()

        events = []
        bot = FakeBot(events)
        request = SimpleNamespace(
            chat=SimpleNamespace(id=-100123),
            bot=bot,
            from_user=SimpleNamespace(
                id=556,
                first_name="Adult",
                last_name="Content",
                username="safe_user",
            ),
            user_chat_id=778,
        )

        async def approve():
            events.append(("approve",))

        async def decline():
            events.append(("decline",))

        request.approve = approve
        request.decline = decline
        monkeypatch.setattr(handlers, "database_path", db_path)
        monkeypatch.setattr(handlers, "image_moderator", None)

        async def no_profile_image(_bot, _user_id):
            return None

        monkeypatch.setattr(handlers, "_get_profile_image", no_profile_image)
        await handlers.screen_join_request(request)

        assert [event[0] for event in events] == ["send", "decline"]
        assert "declined" in events[0][2].lower()

    asyncio.run(run())
