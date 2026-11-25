import asyncio

import aiosqlite
import pytest

from garuda.database import Database
from garuda.plugins.sm_feed.service import SMFeedService


@pytest.mark.parametrize(
    ("platform", "source_id"),
    [
        ("youtube", "UC1234567890123456789012"),
        ("instagram", "17841400000000000"),
        ("facebook", "123456789012345"),
    ],
)
def test_official_social_platform_source_ids(platform, source_id):
    assert SMFeedService.validate_source(platform, source_id) == source_id


@pytest.mark.parametrize(
    ("platform", "source_id"),
    [
        ("youtube", "not-a-channel-id"),
        ("instagram", "@personal_account"),
        ("facebook", "page-name"),
        ("twitter", "123"),
        ("instagram", "contains spaces"),
    ],
)
def test_rejects_unsupported_or_invalid_social_source_ids(platform, source_id):
    with pytest.raises(ValueError):
        SMFeedService.validate_source(platform, source_id)



def test_sm_feed_fetches_each_source_once_for_multiple_groups(tmp_path):
    async def run():
        database_path = str(tmp_path / "garuda.sqlite3")
        await Database(database_path).initialize()
        async with aiosqlite.connect(database_path) as db:
            await db.executemany(
                "INSERT INTO sm_feed_sources(chat_id, platform, source_id, last_item_id, enabled) "
                "VALUES(?, 'youtube', 'UC1234567890123456789012', 'latest', 1)",
                [(1001,), (1002,)],
            )
            await db.commit()

        service = SMFeedService(None, database_path)
        calls = 0

        async def fake_fetch_latest(platform, source_id):
            nonlocal calls
            calls += 1
            return [{"id": "latest", "title": "Latest", "url": "https://youtube.com/watch?v=dQw4w9WgXcQ", "description": ""}]

        service.fetch_latest = fake_fetch_latest
        await service.poll_once()
        assert calls == 1

    asyncio.run(run())
