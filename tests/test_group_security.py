from garuda.plugins.group_security.service import (
    CAPTCHA_MAX_ATTEMPTS,
    FLOOD_MESSAGE_LIMIT,
    RAID_JOIN_LIMIT,
    create_captcha,
    captcha_question,
    should_trigger_flood,
    should_trigger_raid,
)


def test_flood_threshold_requires_seven_messages_in_eight_seconds():
    now = 100.0
    assert not should_trigger_flood([now - 7, now - 6, now - 5, now - 4, now - 3, now - 2], now=now)
    assert should_trigger_flood([now - 7, now - 6, now - 5, now - 4, now - 3, now - 2, now], now=now)
    assert FLOOD_MESSAGE_LIMIT == 7


def test_raid_threshold_requires_eight_joins_in_ten_seconds():
    now = 100.0
    assert not should_trigger_raid([now - 9] * 7, now=now)
    assert should_trigger_raid([now - 9] * 8, now=now)
    assert RAID_JOIN_LIMIT == 8


def test_old_events_do_not_trigger_flood_or_raid():
    now = 100.0
    assert not should_trigger_flood([now - 20] * 8, now=now)
    assert not should_trigger_raid([now - 20] * 9, now=now)


def test_captcha_has_three_distinct_options_and_one_answer():
    challenge = create_captcha()
    assert len(challenge.options) == 3
    assert len(set(challenge.options)) == 3
    assert challenge.answer in challenge.options
    assert CAPTCHA_MAX_ATTEMPTS == 3


def test_captcha_question_does_not_disclose_the_answer():
    challenge = create_captcha()
    question = captcha_question(challenge)
    assert f"{challenge.left} + {challenge.right}" in question
    assert str(challenge.answer) not in question
