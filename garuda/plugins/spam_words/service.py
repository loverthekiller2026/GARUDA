from __future__ import annotations

import re
import unicodedata


def normalize_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    value = re.sub(r"[\u200b-\u200f\uFEFF]", "", value)
    value = re.sub(r"[^\w]+", " ", value, flags=re.UNICODE)
    return " ".join(value.split())


def contains_blocked_word(text: str, words: list[str]) -> str | None:
    normalized_text = f" {normalize_text(text)} "
    for original in words:
        normalized_word = normalize_text(original)
        if normalized_word and f" {normalized_word} " in normalized_text:
            return original
    return None
