from garuda.plugins.cross_group_matching.handlers import parse_public_group_reference


def test_parse_public_group_username_and_link():
    assert parse_public_group_reference("@sample_group") == "@sample_group"
    assert parse_public_group_reference("https://t.me/sample_group") == "@sample_group"
    assert parse_public_group_reference("t.me/sample_group/123") is None


def test_private_invite_links_are_not_resolvable():
    assert parse_public_group_reference("https://t.me/+AbCdEf123456") is None
    assert parse_public_group_reference("https://t.me/c/123456/10") is None
