from __future__ import annotations

import ipaddress
import json
import re
from urllib.parse import urlparse

import aiohttp


SHORTENERS = {
    "bit.ly", "tinyurl.com", "t.co", "cutt.ly", "is.gd",
    "rebrand.ly", "rb.gy", "tiny.cc", "shorturl.at", "ow.ly",
}
BRANDS = {
    "telegram": "telegram.org",
    "google": "google.com",
    "facebook": "facebook.com",
    "instagram": "instagram.com",
    "metamask": "metamask.io",
    "binance": "binance.com",
    "coinbase": "coinbase.com",
    "microsoft": "microsoft.com",
    "apple": "apple.com",
    "paypal": "paypal.com",
}
BAIT_PHRASES = (
    "free gift", "claim your prize", "verify your account", "account suspended",
    "urgent action", "wallet connect", "seed phrase", "recovery phrase",
    "share your otp", "send otp", "double your crypto", "free airdrop",
    "claim reward", "bank kyc", "password expired",
    "സൗജന്യ സമ്മാനം", "അക്കൗണ്ട് സ്ഥിരീകരിക്കുക", "ഒടിപി അയക്കൂ",
    "പാസ്വേഡ് നൽകുക", "സമ്മാനം ക്ലെയിം", "വാലറ്റ് കണക്ട്",
    "otp ayakku", "account verify cheyyu", "free gift kittum",
    "prize claim cheyyu", "wallet connect cheyyu",
)
URL_PATTERN = re.compile(r"https?://[^\s<>()\[\]{}]+", re.IGNORECASE)


def extract_urls(text: str, entities=None) -> list[str]:
    found = set(URL_PATTERN.findall(text or ""))
    for entity in entities or []:
        kind = getattr(entity.type, "value", entity.type)
        if kind == "text_link" and getattr(entity, "url", None):
            found.add(entity.url)
        elif kind == "url":
            value = (text or "")[entity.offset:entity.offset + entity.length]
            if value:
                found.add(value)
    return sorted(found)


def _trusted(host: str, trusted_domains: set[str]) -> bool:
    return any(host == domain or host.endswith("." + domain) for domain in trusted_domains)


def heuristic_scan(text: str, urls: list[str], trusted_domains: set[str] | None = None) -> dict | None:
    trusted_domains = trusted_domains or set()
    score = 0
    reasons: list[str] = []
    lowered = (text or "").casefold()
    bait = [phrase for phrase in BAIT_PHRASES if phrase in lowered]
    has_untrusted_url = False

    for raw_url in urls:
        parsed = urlparse(raw_url if "://" in raw_url else f"https://{raw_url}")
        host = (parsed.hostname or "").casefold().rstrip(".")
        if not host or _trusted(host, trusted_domains):
            continue
        has_untrusted_url = True
        if host in SHORTENERS:
            score += 2
            reasons.append(f"URL shortener: {host}")
        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            score += 3
            reasons.append("Link uses a raw IP address")
        if "xn--" in host:
            score += 3
            reasons.append("Punycode / look-alike domain")
        labels = host.split(".")
        if len(labels) >= 4:
            score += 1
            reasons.append("Unusually deep subdomain")
        for brand, official_domain in BRANDS.items():
            if brand in host and not (host == official_domain or host.endswith("." + official_domain)):
                score += 2
                reasons.append(f"Possible {brand} impersonation domain")
                break

    if has_untrusted_url and bait:
        score += 2
        reasons.append("Scam-style urgency, credential, prize or wallet wording")

    if score < 2:
        return None
    return {"score": score, "reasons": list(dict.fromkeys(reasons))}


class FraudDetector:
    def __init__(self, settings):
        self.api_url = settings.chatbot_api_url
        self.api_key = settings.chatbot_api_key
        self.model = settings.chatbot_model

    async def _ai_review(self, text: str, urls: list[str]) -> str | None:
        if not (self.api_url and self.api_key and self.model):
            return None
        timeout = aiohttp.ClientTimeout(total=20, connect=8)
        prompt = (
            "Classify this Telegram group message for phishing, impersonation, credential theft, "
            "fake giveaways, wallet scams or malicious links. Return only JSON with keys "
            "suspicious (boolean) and reason (short string). Do not treat ordinary news links as scams.\n"
            f"Message: {text[:1500]}\nLinks: {', '.join(urls)[:1000]}"
        )
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    self.api_url,
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json={
                        "model": self.model,
                        "messages": [
                            {"role": "system", "content": "You are a cautious anti-phishing classifier."},
                            {"role": "user", "content": prompt},
                        ],
                        "temperature": 0,
                        "max_tokens": 120,
                    },
                ) as response:
                    if response.status != 200:
                        return None
                    data = await response.json(content_type=None)
            raw = data["choices"][0]["message"]["content"]
            if isinstance(raw, list):
                raw = "".join(str(item.get("text", "")) for item in raw if isinstance(item, dict))
            result = json.loads(str(raw).strip().strip("`"))
            if result.get("suspicious") is True:
                return str(result.get("reason") or "AI review flagged a possible scam.")[:180]
        except Exception:
            return None
        return None

    async def analyze(self, text: str, urls: list[str], trusted_domains: set[str]) -> dict | None:
        result = heuristic_scan(text, urls, trusted_domains)
        if result is None:
            return None
        ai_reason = await self._ai_review(text, urls)
        if ai_reason:
            if result is None:
                result = {"score": 2, "reasons": []}
            result["score"] += 2
            result["reasons"].append(f"AI review: {ai_reason}")
        return result
