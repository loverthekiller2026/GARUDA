from __future__ import annotations

import random
import time
from dataclasses import dataclass


FLOOD_WINDOW_SECONDS = 8
FLOOD_MESSAGE_LIMIT = 7
FLOOD_MUTE_SECONDS = 30
RAID_WINDOW_SECONDS = 10
RAID_JOIN_LIMIT = 8
RAID_LOCK_SECONDS = 300
CAPTCHA_TTL_SECONDS = 120
CAPTCHA_MAX_ATTEMPTS = 3


def count_recent(timestamps: list[float], *, now: float, window: int) -> int:
    return sum(1 for stamp in timestamps if now - stamp <= window)


def should_trigger_flood(timestamps: list[float], *, now: float | None = None) -> bool:
    current = time.time() if now is None else now
    return count_recent(timestamps, now=current, window=FLOOD_WINDOW_SECONDS) >= FLOOD_MESSAGE_LIMIT


def should_trigger_raid(join_timestamps: list[float], *, now: float | None = None) -> bool:
    current = time.time() if now is None else now
    return count_recent(join_timestamps, now=current, window=RAID_WINDOW_SECONDS) >= RAID_JOIN_LIMIT


@dataclass(frozen=True)
class CaptchaChallenge:
    left: int
    right: int
    answer: int
    options: tuple[int, int, int]


def create_captcha(rng: random.Random | None = None) -> CaptchaChallenge:
    source = rng or random.SystemRandom()
    left = source.randint(2, 9)
    right = source.randint(1, 9)
    answer = left + right
    options = {answer}
    while len(options) < 3:
        options.add(answer + source.choice((-3, -2, -1, 1, 2, 3)))
    return CaptchaChallenge(left=left, right=right, answer=answer, options=tuple(source.sample(sorted(options), 3)))


def captcha_question(challenge: CaptchaChallenge) -> str:
    # The question is deliberately simple; the answer/options are stored per user.
    return f"What is {challenge.left} + {challenge.right}? Choose the correct answer:"
