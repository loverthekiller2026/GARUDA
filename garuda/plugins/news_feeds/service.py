from __future__ import annotations

import asyncio
import html
import ipaddress
import logging
import re
import socket
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urlparse

import aiohttp
import aiosqlite
from aiogram import Bot

log = logging.getLogger(__name__)

DEFAULT_FEEDS = (
    ("OneIndia Malayalam", "https://malayalam.oneindia.com/rss/feeds/malayalam-news-fb.xml"),
    ("Janabhoomi Kerala", "https://janabhoominews.com/rss/category/kerala"),
)


class _PublicDNSResolver(aiohttp.abc.AbstractResolver):
    """Resolve feed hosts and reject any private, loopback or reserved address."""

    def __init__(self):
        self._resolver = aiohttp.resolver.DefaultResolver()

    async def resolve(self, host, port=0, family=socket.AF_INET):
        records = await self._resolver.resolve(host, port, family)
        if not records:
            raise OSError(f"Feed host {host!r} did not resolve.")
        for record in records:
            address = ipaddress.ip_address(record["host"])
            if not address.is_global:
                raise OSError(f"Feed host {host!r} resolves to a non-public IP address.")
        return records

    async def close(self):
        await self._resolver.close()


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _clean_markup(value: str) -> str:
    parser = _TextExtractor()
    try:
        parser.feed(value)
        return " ".join(" ".join(parser.parts).split())[:350]
    except Exception:
        return re.sub(r"<[^>]+>", " ", value)[:350]


def _child_text(element, names: set[str]) -> str:
    for child in list(element):
        if child.tag.rsplit("}", 1)[-1].lower() in names:
            if child.attrib.get("href"):
                return child.attrib["href"]
            return "".join(child.itertext()).strip()
    return ""


def _parse_xml_payload(payload: bytes):
    """Parse RSS/Atom XML, recovering from invalid or truncated text bytes."""
    try:
        return ET.fromstring(payload)
    except ET.ParseError as original_error:
        # Some publishers emit a feed with a broken UTF-8 character sequence.
        # Retry after replacing undecodable bytes; valid XML structure is still
        # required, so genuinely malformed/truncated documents remain rejected.
        declaration = re.match(
            rb"""\\s*<\\?xml[^>]*encoding=[\\"']([^\\"']+)[\\"']""",
            payload[:256],
            flags=re.IGNORECASE,
        )
        encoding = declaration.group(1).decode("ascii", errors="ignore") if declaration else "utf-8-sig"
        try:
            decoded = payload.decode(encoding, errors="replace")
        except LookupError:
            decoded = payload.decode("utf-8-sig", errors="replace")
        try:
            return ET.fromstring(decoded)
        except ET.ParseError:
            raise original_error


def parse_feed_xml(payload: bytes) -> tuple[str, list[dict[str, str]]]:
    root = _parse_xml_payload(payload)
    root_name = root.tag.rsplit("}", 1)[-1].lower()
    channel = root if root_name == "feed" else next(
        (node for node in root.iter() if node.tag.rsplit("}", 1)[-1].lower() == "channel"),
        root,
    )
    feed_name = _child_text(channel, {"title"}) or "News Feed"
    entries = []
    for element in channel.iter():
        tag = element.tag.rsplit("}", 1)[-1].lower()
        if tag not in {"item", "entry"}:
            continue
        title = _child_text(element, {"title"})
        link = _child_text(element, {"link"})
        item_id = _child_text(element, {"guid", "id"}) or link or title
        summary = _child_text(element, {"description", "summary", "encoded", "content"})
        parsed_link = urlparse(link)
        if title and item_id and parsed_link.scheme in {"http", "https"} and parsed_link.netloc:
            entries.append({
                "id": item_id[:500],
                "title": _clean_markup(title),
                "link": link[:1500],
                "summary": _clean_markup(summary),
            })
    return feed_name, entries


def validate_feed_url(url: str) -> str:
    value = url.strip()
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("HTTPS RSS URL മാത്രം അനുവദിക്കും.")
    if parsed.username or parsed.password:
        raise ValueError("URL-ൽ username/password അനുവദിക്കില്ല.")
    host = parsed.hostname.casefold().rstrip(".")
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise ValueError("Local/private host URLs അനുവദിക്കില്ല.")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("RSS URL port ശരിയല്ല.") from exc
    if port not in (None, 443):
        raise ValueError("HTTPS port 443 മാത്രം അനുവദിക്കും.")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None and not address.is_global:
        raise ValueError("Private/reserved IP addresses അനുവദിക്കില്ല.")
    return value


class NewsFeedService:
    def __init__(self, bot: Bot, database_path: str):
        self.bot = bot
        self.database_path = database_path
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        if not self._task or self._task.done():
            self._task = asyncio.create_task(self._run(), name="garuda-news-feeds")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def fetch_feed(self, url: str) -> tuple[str, list[dict[str, str]]]:
        timeout = aiohttp.ClientTimeout(total=20, connect=8)
        connector = aiohttp.TCPConnector(
            resolver=_PublicDNSResolver(),
            use_dns_cache=False,
        )
        async with aiohttp.ClientSession(timeout=timeout, connector=connector) as session:
            async with session.get(
                url,
                headers={"User-Agent": "GARUDA-NewsBot/1.0", "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml"},
                allow_redirects=False,
            ) as response:
                if response.status in {301, 302, 303, 307, 308}:
                    raise RuntimeError("RSS URL redirects; configure the final HTTPS feed URL directly.")
                if response.status != 200:
                    raise RuntimeError(f"RSS HTTP {response.status}")
                if response.content_length and response.content_length > 2_000_000:
                    raise RuntimeError("RSS feed exceeds 2 MB limit")
                payload = await response.content.read(2_000_001)
                if len(payload) > 2_000_000:
                    raise RuntimeError("RSS feed exceeds 2 MB limit")
        return parse_feed_xml(payload)

    async def add_feed(self, chat_id: int, url: str) -> str:
        url = validate_feed_url(url)
        feed_name, entries = await self.fetch_feed(url)
        if not entries:
            raise ValueError("ഈ RSS feed-ൽ news entries കണ്ടെത്തിയില്ല.")
        async with aiosqlite.connect(self.database_path) as db:
            cursor = await db.execute(
                "SELECT value FROM plugin_settings WHERE chat_id=? AND plugin='news_feeds' AND setting='enabled'",
                (chat_id,),
            )
            setting = await cursor.fetchone()
            enabled = 1 if setting and setting[0] == "true" else 0
            await db.execute(
                "INSERT INTO news_feeds(chat_id, feed_url, feed_name, last_item_id, enabled) "
                "VALUES(?, ?, ?, ?, ?) ON CONFLICT(chat_id, feed_url) DO UPDATE SET "
                "feed_name=excluded.feed_name, enabled=excluded.enabled",
                (chat_id, url, feed_name, entries[0]["id"], enabled),
            )
            await db.commit()
        return feed_name

    async def add_defaults(self, chat_id: int) -> int:
        added = 0
        for name, url in DEFAULT_FEEDS:
            try:
                await self.add_feed(chat_id, url)
                added += 1
            except Exception:
                log.exception("Could not add default RSS feed %s", name)
        return added

    async def list_feeds(self, chat_id: int):
        async with aiosqlite.connect(self.database_path) as db:
            cursor = await db.execute(
                "SELECT feed_name, feed_url, enabled FROM news_feeds WHERE chat_id=? ORDER BY feed_name",
                (chat_id,),
            )
            return await cursor.fetchall()

    async def remove_feed(self, chat_id: int, url: str) -> bool:
        async with aiosqlite.connect(self.database_path) as db:
            cursor = await db.execute(
                "DELETE FROM news_feeds WHERE chat_id=? AND feed_url=?",
                (chat_id, url),
            )
            await db.commit()
        return cursor.rowcount > 0

    async def set_enabled(self, chat_id: int, enabled: bool) -> None:
        async with aiosqlite.connect(self.database_path) as db:
            await db.execute(
                "INSERT INTO plugin_settings(chat_id, plugin, setting, value) VALUES(?, 'news_feeds', 'enabled', ?) "
                "ON CONFLICT(chat_id, plugin, setting) DO UPDATE SET value=excluded.value",
                (chat_id, "true" if enabled else "false"),
            )
            await db.execute(
                "UPDATE news_feeds SET enabled=? WHERE chat_id=?",
                (1 if enabled else 0, chat_id),
            )
            await db.commit()

    async def poll_once(self) -> None:
        async with aiosqlite.connect(self.database_path) as db:
            cursor = await db.execute(
                "SELECT chat_id, feed_url, feed_name, last_item_id FROM news_feeds WHERE enabled=1"
            )
            rows = await cursor.fetchall()

        for chat_id, url, saved_name, last_item_id in rows:
            try:
                feed_name, entries = await self.fetch_feed(url)
                if not entries:
                    continue
                new_entries = []
                for entry in entries:
                    if entry["id"] == last_item_id:
                        break
                    new_entries.append(entry)
                if not new_entries:
                    continue
                for entry in reversed(new_entries[:5]):
                    title = html.escape(entry["title"])
                    summary = html.escape(entry["summary"])
                    link = html.escape(entry["link"], quote=True)
                    text = f"📰 <b>{title}</b>\n"
                    if summary:
                        text += f"{summary}\n"
                    text += f'<a href="{link}">Read full story</a>\n<i>{html.escape(feed_name or saved_name)}</i>'
                    await self.bot.send_message(int(chat_id), text, disable_web_page_preview=False)
                async with aiosqlite.connect(self.database_path) as db:
                    await db.execute(
                        "UPDATE news_feeds SET feed_name=?, last_item_id=? WHERE chat_id=? AND feed_url=?",
                        (feed_name or saved_name, entries[0]["id"], chat_id, url),
                    )
                    await db.commit()
            except ET.ParseError as exc:
                # Isolate a broken publisher feed. The scheduler continues with
                # other feeds and retries this URL on the next polling cycle.
                log.warning(
                    "Skipping malformed RSS/Atom feed %s in %s; will retry next poll: %s",
                    url, chat_id, exc,
                )
            except Exception:
                log.exception("News feed poll failed for %s in %s", url, chat_id)

    async def _run(self) -> None:
        while True:
            try:
                await self.poll_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("News feed scheduler failed")
            await asyncio.sleep(300)
