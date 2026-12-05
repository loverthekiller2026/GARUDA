import asyncio
from types import SimpleNamespace

import aiosqlite

from garuda.database import Database
from garuda.plugins.complaint_applications import handlers


class FakeBot:
    def __init__(self):
        self.sent = []
        self.copied = []

    async def send_message(self, chat_id, text, **kwargs):
        self.sent.append((chat_id, text, kwargs))
        return SimpleNamespace(message_id=900)

    async def copy_message(self, **kwargs):
        self.copied.append(kwargs)
        return SimpleNamespace(message_id=901)

    async def get_chat_member(self, chat_id, user_id):
        from aiogram.enums import ChatMemberStatus
        return SimpleNamespace(status=ChatMemberStatus.ADMINISTRATOR)


class FakeMessage:
    def __init__(self, bot, chat_id, user_id, text="", message_id=1):
        self.bot = bot
        self.chat = SimpleNamespace(type="private", id=chat_id)
        self.from_user = SimpleNamespace(id=user_id, full_name="Test Applicant")
        self.text = text
        self.message_id = message_id
        self.answers = []
        self.document = None
        self.photo = None

    async def answer(self, text, **kwargs):
        self.answers.append(text)

    async def reply(self, text, **kwargs):
        self.answers.append(text)


def test_complaint_draft_accepts_one_pdf_and_three_evidence_photos(tmp_path, monkeypatch):
    async def run():
        db_path = str(tmp_path / "garuda.sqlite3")
        await Database(db_path).initialize()
        async with aiosqlite.connect(db_path) as db:
            await db.execute(
                "INSERT INTO plugin_settings(chat_id, plugin, setting, value) VALUES(0, 'help_desk', 'support_group_id', '-100123')"
            )
            await db.commit()
        monkeypatch.setattr(handlers, "database_path", db_path)
        monkeypatch.setattr(handlers, "support_channel_url", "https://t.me/support_channel")

        bot = FakeBot()
        start = FakeMessage(bot, 111, 555, "/complaint Account issue")
        await handlers.start_complaint(start)
        assert "draft" in start.answers[0].lower()

        pdf = FakeMessage(bot, 111, 555, message_id=10)
        pdf.document = SimpleNamespace(
            mime_type="application/pdf", file_name="application.pdf", file_size=2048
        )
        await handlers.collect_pdf(pdf)

        for index in range(3):
            photo = FakeMessage(bot, 111, 555, message_id=20 + index)
            photo.photo = [SimpleNamespace(file_id=f"photo-{index}")]
            await handlers.collect_evidence(photo)

        fourth = FakeMessage(bot, 111, 555, message_id=30)
        fourth.photo = [SimpleNamespace(file_id="photo-4")]
        await handlers.collect_evidence(fourth)
        assert "3" in fourth.answers[0]

        submit = FakeMessage(bot, 111, 555, "/submitcomplaint")
        await handlers.submit_complaint(submit)
        assert len(bot.copied) == 4
        assert all(item["chat_id"] == -100123 for item in bot.copied)
        assert "വിജയകരമായി" in submit.answers[0]

        async with aiosqlite.connect(db_path) as db:
            cursor = await db.execute("SELECT status FROM complaint_cases WHERE user_id=555")
            assert (await cursor.fetchone())[0] == "submitted"
            cursor = await db.execute("SELECT COUNT(*) FROM complaint_attachments")
            assert (await cursor.fetchone())[0] == 4

    asyncio.run(run())


def test_only_support_admin_can_reject_and_applicant_is_notified(tmp_path, monkeypatch):
    async def run():
        db_path = str(tmp_path / "garuda.sqlite3")
        await Database(db_path).initialize()
        async with aiosqlite.connect(db_path) as db:
            cursor = await db.execute(
                "INSERT INTO complaint_cases(user_id, support_chat_id, subject, status) VALUES(555, -100123, 'Test', 'submitted')"
            )
            case_id = cursor.lastrowid
            await db.commit()
        monkeypatch.setattr(handlers, "database_path", db_path)

        bot = FakeBot()
        edited = []
        async def edit_reply_markup(**kwargs):
            edited.append(kwargs)

        callback_message = SimpleNamespace(
            chat=SimpleNamespace(id=-100123),
            edit_reply_markup=edit_reply_markup,
        )
        callback = SimpleNamespace(
            message=callback_message,
            data=f"complaint:reject:{case_id}",
            from_user=SimpleNamespace(id=777),
            bot=bot,
            answers=[],
        )
        async def answer(text="", **kwargs):
            callback.answers.append(text)
        callback.answer = answer

        await handlers.authority_case_action(callback)
        async with aiosqlite.connect(db_path) as db:
            cursor = await db.execute("SELECT status FROM complaint_cases WHERE case_id=?", (case_id,))
            assert (await cursor.fetchone())[0] == "rejected"
        assert bot.sent[0][0] == 555
        assert "നിരസിച്ചു" in bot.sent[0][1]
        assert edited

    asyncio.run(run())
