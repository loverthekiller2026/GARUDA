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
        self.documents = []

    async def answer(self, text, **kwargs):
        self.answers.append(text)

    async def reply(self, text, **kwargs):
        self.answers.append(text)

    async def answer_document(self, document, **kwargs):
        self.documents.append((document, kwargs))
        return SimpleNamespace(message_id=700)


def test_guided_application_pdf_requires_applicant_confirmation(tmp_path, monkeypatch):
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

        start = FakeMessage(bot, 111, 555, "/complaint")
        await handlers.start_complaint(start)
        assert start.answers and "ഏത് രീതിയിൽ" in start.answers[0]
        mode_callback = SimpleNamespace(
            message=start, data="complaint:mode:named",
            from_user=SimpleNamespace(id=555), answers=[],
        )
        async def mode_answer(text="", **kwargs):
            mode_callback.answers.append(text)
        mode_callback.answer = mode_answer
        await handlers.choose_complaint_mode(mode_callback)
        assert "1/8" in start.answers[-1]

        values = [
            "Test Applicant", "+91 9876543210", "Punalur, Kerala",
            "Account issue", "2026-12-01", "Full incident details here",
            "Please investigate and take action", "അതെ",
        ]
        for index, value in enumerate(values):
            answer = FakeMessage(bot, 111, 555, value, message_id=10 + index)
            await handlers.collect_answer(answer)
        assert "എല്ലാ വിവരങ്ങളും ലഭിച്ചു" in answer.answers[0]

        # Preview produces a PDF in the applicant's DM, but does not submit it.
        preview = FakeMessage(bot, 111, 555, "/previewcomplaint")
        await handlers.preview_complaint(preview)
        assert len(preview.documents) == 1
        assert "Verify & Submit" in preview.documents[0][1]["caption"]
        async with aiosqlite.connect(db_path) as db:
            cursor = await db.execute("SELECT status FROM complaint_cases WHERE user_id=555")
            assert (await cursor.fetchone())[0] == "draft"
            cursor = await db.execute("SELECT COUNT(*) FROM complaint_attachments WHERE kind='pdf'")
            assert (await cursor.fetchone())[0] == 1

        # Only the applicant's explicit confirmation delivers the generated PDF.
        edited = []
        async def edit_reply_markup(**kwargs):
            edited.append(kwargs)
        callback_message = SimpleNamespace(
            chat=SimpleNamespace(id=111, type="private"),
            answer=preview.answer,
            edit_reply_markup=edit_reply_markup,
        )
        callback = SimpleNamespace(
            message=callback_message,
            data="complaint:verify:1",
            from_user=SimpleNamespace(id=555, full_name="Test Applicant"),
            bot=bot,
            answers=[],
        )
        async def callback_answer(text="", **kwargs):
            callback.answers.append(text)
        callback.answer = callback_answer
        await handlers.authority_case_action(callback)

        assert len(bot.copied) == 1
        assert bot.copied[0]["chat_id"] == -100123
        assert bot.copied[0]["from_chat_id"] == 111
        assert "വിജയകരമായി സമർപ്പിച്ചു" in preview.answers[-1]
        async with aiosqlite.connect(db_path) as db:
            cursor = await db.execute("SELECT status FROM complaint_cases WHERE user_id=555")
            assert (await cursor.fetchone())[0] == "submitted"
            cursor = await db.execute("SELECT COUNT(*) FROM complaint_responses WHERE case_id=1")
            assert (await cursor.fetchone())[0] == 8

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



def test_anonymous_report_hides_applicant_identity_from_support_group(tmp_path, monkeypatch):
    async def run():
        db_path = str(tmp_path / "garuda.sqlite3")
        await Database(db_path).initialize()
        async with aiosqlite.connect(db_path) as db:
            await db.execute(
                "INSERT INTO plugin_settings(chat_id, plugin, setting, value) VALUES(0, 'help_desk', 'support_group_id', '-100123')"
            )
            await db.commit()
        monkeypatch.setattr(handlers, "database_path", db_path)
        monkeypatch.setattr(handlers, "support_channel_url", None)
        bot = FakeBot()
        applicant = FakeMessage(bot, 111, 555, "/complaint")
        await handlers.start_complaint(applicant)

        mode = SimpleNamespace(
            message=applicant,
            data="complaint:mode:anonymous",
            from_user=SimpleNamespace(id=555),
            answers=[],
        )
        async def mode_answer(text="", **kwargs):
            mode.answers.append(text)
        mode.answer = mode_answer
        await handlers.choose_complaint_mode(mode)
        assert "Anonymous mode" in applicant.answers[-1]
        assert "1/6" in applicant.answers[-1]

        answers = [
            "Town centre only", "Harassment report", "2026-12-03",
            "A person has repeatedly sent threatening messages. No names or phone numbers included.",
            "Please investigate confidentially", "അതെ",
        ]
        for index, value in enumerate(answers):
            msg = FakeMessage(bot, 111, 555, value, message_id=30 + index)
            await handlers.collect_answer(msg)

        preview = FakeMessage(bot, 111, 555, "/previewcomplaint")
        await handlers.preview_complaint(preview)
        document = preview.documents[0][0]
        pdf_bytes = document.data
        assert b"ANONYMOUS" in pdf_bytes
        assert b"555" not in pdf_bytes

        callback_message = SimpleNamespace(
            chat=SimpleNamespace(id=111, type="private"),
            answer=preview.answer,
            edit_reply_markup=lambda **kwargs: asyncio.sleep(0),
        )
        callback = SimpleNamespace(
            message=callback_message,
            data="complaint:verify:1",
            from_user=SimpleNamespace(id=555, full_name="Private Applicant Name"),
            bot=bot,
            answers=[],
        )
        async def callback_answer(text="", **kwargs):
            callback.answers.append(text)
        callback.answer = callback_answer
        await handlers.authority_case_action(callback)

        case_card = bot.sent[0][1]
        assert "Anonymous report" in case_card
        assert "Private Applicant Name" not in case_card
        assert "555" not in case_card
        assert "Telegram ID" not in case_card
        assert len(bot.copied) == 1
        async with aiosqlite.connect(db_path) as db:
            cursor = await db.execute(
                "SELECT status, is_anonymous FROM complaint_cases WHERE case_id=1"
            )
            row = await cursor.fetchone()
            assert row == ("submitted", 1)

    asyncio.run(run())


