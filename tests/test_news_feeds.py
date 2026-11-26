import asyncio
import xml.etree.ElementTree as ET

import pytest

from garuda.plugins.news_feeds.service import (
    _PublicDNSResolver,
    parse_feed_xml,
    validate_feed_url,
)


def test_parse_rss_feed():
    xml = b"""<rss><channel><title>Kerala News</title><item><title>Headline</title><link>https://example.com/story</link><guid>item-1</guid><description><![CDATA[<p>Short summary</p>]]></description></item></channel></rss>"""
    name, entries = parse_feed_xml(xml)
    assert name == "Kerala News"
    assert entries[0]["id"] == "item-1"
    assert entries[0]["title"] == "Headline"
    assert entries[0]["summary"] == "Short summary"


def test_parse_atom_feed():
    xml = b"""<feed xmlns="http://www.w3.org/2005/Atom"><title>Atom News</title><entry><id>entry-1</id><title>Atom Headline</title><link href="https://example.com/atom"/></entry></feed>"""
    name, entries = parse_feed_xml(xml)
    assert name == "Atom News"
    assert entries[0]["link"] == "https://example.com/atom"


def test_only_https_feed_urls_are_accepted():
    assert validate_feed_url("https://example.com/rss.xml") == "https://example.com/rss.xml"
    with pytest.raises(ValueError):
        validate_feed_url("http://example.com/rss.xml")


@pytest.mark.parametrize(
    "url",
    [
        "https://127.0.0.1/feed.xml",
        "https://10.0.0.8/feed.xml",
        "https://[::1]/feed.xml",
        "https://localhost/feed.xml",
        "https://metadata.internal/feed.xml",
        "https://user:pass@example.com/feed.xml",
        "https://example.com:8443/feed.xml",
    ],
)
def test_rejects_private_or_unsafe_feed_urls(url):
    with pytest.raises(ValueError):
        validate_feed_url(url)



def test_feed_dns_resolver_rejects_private_resolution():
    async def run():
        resolver = _PublicDNSResolver()

        class FakeResolver:
            async def resolve(self, host, port, family):
                return [{"host": "127.0.0.1"}]

            async def close(self):
                return None

        resolver._resolver = FakeResolver()
        with pytest.raises(OSError):
            await resolver.resolve("attacker.example", 443)
        await resolver.close()

    asyncio.run(run())



def test_parse_feed_recovers_from_invalid_utf8_character_bytes():
    xml = (
        b"<rss><channel><title>Kerala News</title><item>"
        b"<title>Headline with broken byte: \\xe2</title>"
        b"<link>https://example.com/story</link><guid>item-1</guid>"
        b"</item></channel></rss>"
    )
    name, entries = parse_feed_xml(xml)
    assert name == "Kerala News"
    assert entries[0]["id"] == "item-1"
    assert "Headline with broken byte" in entries[0]["title"]


def test_parse_feed_still_rejects_broken_xml_structure():
    xml = b"<rss><channel><item><title>Unclosed</item></channel></rss>"
    with pytest.raises(ET.ParseError):
        parse_feed_xml(xml)
