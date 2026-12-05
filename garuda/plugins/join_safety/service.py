from __future__ import annotations

import base64
import json
import logging
import re
import unicodedata
from dataclasses import dataclass

import aiohttp

log = logging.getLogger(__name__)

ADULT_TERMS = {
    "porn", "porno", "xxx", "sexchat", "sexvideo", "nudes", "nude",
    "onlyfans", "hentai", "blowjob", "escort", "sexygirl", "sexylady",
    "adult", "adultchat", "sex", "sexy", "erotic", "pornhub", "18plus", "18+", "nsfw", "മുതിർന്നവർക്കുള്ള",
}


def contains_adult_text(*values: str | None) -> bool:
    for value in values:
        if not value:
            continue
        normalized_chars = []
        for char in unicodedata.normalize("NFKC", value.casefold()):
            category = unicodedata.category(char)
            normalized_chars.append(char if category[0] in {"L", "M", "N"} or char == "+" else " ")
        normalized = " ".join("".join(normalized_chars).split())
        compact = normalized.replace(" ", "")
        words = set(normalized.split())
        if words & ADULT_TERMS:
            return True
        if any(term.replace(" ", "") in compact for term in ADULT_TERMS if len(term) >= 5):
            return True
    return False


def looks_obviously_fake_name(first_name: str | None, last_name: str | None = None) -> bool:
    full = " ".join(part.strip() for part in (first_name, last_name) if part and part.strip())
    if not full:
        return True
    letters = [c for c in full if c.isalpha()]
    if not letters:
        return True
    if len(letters) >= 7 and len(set(c.casefold() for c in letters)) == 1:
        return True
    if re.search(r"(.)\1{5,}", full, re.IGNORECASE):
        return True
    latin_words = re.findall(r"[A-Za-z]{7,}", full)
    if latin_words:
        vowels = set("aeiouy")
        if any(not (set(word.casefold()) & vowels) for word in latin_words):
            return True
    return False


@dataclass(frozen=True)
class ImageAssessment:
    adult_content: bool = False
    human_face_present: bool = False
    confidence: float = 0.0
    available: bool = False
    reason: str = ""


class ProfileImageModerator:
    """Optional OpenAI-compatible vision screening. Cannot verify photo provenance."""

    def __init__(self, api_url: str | None, api_key: str | None, model: str | None):
        self.api_url = api_url
        self.api_key = api_key
        self.model = model

    @property
    def configured(self) -> bool:
        return bool(self.api_url and self.api_key and self.model)

    async def assess(self, image_bytes: bytes) -> ImageAssessment:
        if not self.configured:
            return ImageAssessment()
        encoded = base64.b64encode(image_bytes).decode("ascii")
        prompt = (
            "Moderate this Telegram profile image. Return ONLY JSON with keys: "
            "adult_content (boolean; true only for clearly explicit sexual nudity/content), "
            "human_face_present (boolean; true only if a real-looking human face is visibly present), "
            "confidence (number 0 to 1 for your overall assessment), reason (short string). "
            "Do not infer identity, age, consent, or whether the image is original/stolen/AI-generated. "
            "If uncertain, return false values and low confidence."
        )
        timeout = aiohttp.ClientTimeout(total=25, connect=8)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    self.api_url,
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json={
                        "model": self.model,
                        "messages": [{"role": "user", "content": [
                            {"type": "text", "text": prompt},
                            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encoded}"}},
                        ]}],
                        "temperature": 0,
                        "max_tokens": 160,
                    },
                ) as response:
                    if response.status != 200:
                        log.warning("Profile image moderation returned HTTP %s", response.status)
                        return ImageAssessment()
                    payload = await response.json(content_type=None)
            raw = payload["choices"][0]["message"]["content"]
            if isinstance(raw, list):
                raw = "".join(str(item.get("text", "")) for item in raw if isinstance(item, dict))
            raw = str(raw).strip()
            if raw.startswith("```json"):
                raw = raw[7:]
            if raw.endswith("```"):
                raw = raw[:-3]
            data = json.loads(raw.strip())
            confidence = max(0.0, min(1.0, float(data.get("confidence", 0))))
            return ImageAssessment(
                adult_content=data.get("adult_content") is True and confidence >= 0.85,
                human_face_present=data.get("human_face_present") is True and confidence >= 0.75,
                confidence=confidence,
                available=True,
                reason=str(data.get("reason") or "")[:180],
            )
        except Exception:
            log.exception("Profile image moderation failed; request will not be rejected on image alone")
            return ImageAssessment()
