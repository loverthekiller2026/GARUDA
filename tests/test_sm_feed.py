import pytest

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
