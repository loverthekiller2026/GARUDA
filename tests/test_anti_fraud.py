from garuda.plugins.anti_fraud.service import extract_urls, heuristic_scan


def test_extract_urls_from_message_text():
    assert extract_urls("Visit https://example.com now") == ["https://example.com"]


def test_flags_shortened_prize_link():
    result = heuristic_scan(
        "Claim your prize now: https://bit.ly/abc",
        ["https://bit.ly/abc"],
    )
    assert result is not None
    assert result["score"] >= 2


def test_trusted_domain_is_not_flagged_by_bait_phrase():
    assert heuristic_scan(
        "Claim your prize at https://example.com",
        ["https://example.com"],
        {"example.com"},
    ) is None


def test_raw_ip_link_is_flagged():
    result = heuristic_scan("Open https://192.0.2.10/login", ["https://192.0.2.10/login"])
    assert result is not None
