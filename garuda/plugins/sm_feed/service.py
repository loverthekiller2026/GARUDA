from __future__ import annotations
import asyncio, html, logging, os
from urllib.parse import urlparse
import aiohttp, aiosqlite
from aiogram import Bot

log = logging.getLogger(__name__)
POLL_SECONDS = 90
META_VERSION = os.getenv("META_GRAPH_API_VERSION", "v27.0")

class SMFeedService:
    """Poll official YouTube Data API, Instagram Graph API and Facebook Graph API."""
    def __init__(self, bot: Bot, database_path: str, settings=None):
        self.bot, self.database_path = bot, database_path
        self.settings = settings
        self.meta_version = getattr(settings, "meta_graph_api_version", None) or os.getenv("META_GRAPH_API_VERSION", "v27.0")
        self._task = None
        self._http = None

    async def start(self):
        if not self._task or self._task.done():
            self._http = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=25, connect=8))
            self._task = asyncio.create_task(self._run(), name="garuda-sm-feed")

    async def stop(self):
        if self._task:
            self._task.cancel()
            try: await self._task
            except asyncio.CancelledError: pass
            self._task = None
        if self._http and not self._http.closed: await self._http.close()
        self._http = None

    @staticmethod
    def validate_source(platform: str, source_id: str) -> str:
        platform, source_id = platform.lower(), source_id.strip()
        if platform not in {"youtube", "instagram", "facebook"}:
            raise ValueError("Platform youtube, instagram, facebook എന്നിവയിൽ ഒന്ന് നൽകുക.")
        if not source_id or len(source_id) > 160 or any(c.isspace() for c in source_id):
            raise ValueError("ശരിയായ source ID നൽകുക.")
        if platform == "youtube" and not source_id.startswith("UC"):
            raise ValueError("YouTube Channel ID UC... രൂപത്തിൽ നൽകുക.")
        if platform in {"instagram", "facebook"} and not source_id.isdigit():
            raise ValueError("Instagram User ID / Facebook Page ID numeric ആയിരിക്കണം.")
        return source_id

    async def _get(self, url, params):
        if not self._http or self._http.closed: raise RuntimeError("SM Feed HTTP client not started")
        async with self._http.get(url, params=params) as response:
            data = await response.json(content_type=None)
            if response.status >= 400:
                err = data.get("error", {}).get("message", "API request failed") if isinstance(data, dict) else "API request failed"
                raise RuntimeError(str(err)[:220])
            if not isinstance(data, dict): raise RuntimeError("Invalid API response")
            return data

    async def fetch_latest(self, platform, source_id):
        if platform == "youtube":
            key = (getattr(self.settings, "smfeed_youtube_api_key", None) or os.getenv("SMFEED_YOUTUBE_API_KEY", "")).strip()
            if not key: raise RuntimeError("Railway Variable SMFEED_YOUTUBE_API_KEY set ചെയ്യുക.")
            ch = await self._get("https://www.googleapis.com/youtube/v3/channels", {"part":"contentDetails","id":source_id,"key":key})
            channels = ch.get("items", [])
            if not channels: raise RuntimeError("YouTube channel കണ്ടെത്തിയില്ല.")
            playlist = channels[0]["contentDetails"]["relatedPlaylists"]["uploads"]
            data = await self._get("https://www.googleapis.com/youtube/v3/playlistItems", {"part":"snippet,contentDetails","playlistId":playlist,"maxResults":10,"key":key})
            out = []
            for x in data.get("items", []):
                sn, vid = x.get("snippet", {}), x.get("contentDetails", {}).get("videoId")
                if vid: out.append({"id":vid,"title":sn.get("title","New video"),"url":"https://www.youtube.com/watch?v="+vid,"description":sn.get("description","")[:240]})
            return out
        if platform == "instagram":
            token = (getattr(self.settings, "smfeed_instagram_access_token", None) or os.getenv("SMFEED_INSTAGRAM_ACCESS_TOKEN", "")).strip()
            if not token: raise RuntimeError("Railway Variable SMFEED_INSTAGRAM_ACCESS_TOKEN set ചെയ്യുക.")
            data = await self._get(f"https://graph.instagram.com/{self.meta_version}/{source_id}/media", {"fields":"id,caption,media_type,permalink,timestamp","limit":10,"access_token":token})
            out = []
            for x in data.get("data", []):
                link = x.get("permalink")
                if x.get("id") and link and urlparse(link).scheme == "https":
                    out.append({"id":x["id"],"title":(x.get("caption") or "New Instagram post")[:180],"url":link,"description":x.get("media_type","")})
            return out
        token = (getattr(self.settings, "smfeed_facebook_page_access_token", None) or os.getenv("SMFEED_FACEBOOK_PAGE_ACCESS_TOKEN", "")).strip()
        if not token: raise RuntimeError("Railway Variable SMFEED_FACEBOOK_PAGE_ACCESS_TOKEN set ചെയ്യുക.")
        data = await self._get(f"https://graph.facebook.com/{META_VERSION}/{source_id}/feed", {"fields":"id,message,permalink_url,created_time","limit":10,"access_token":token})
        out = []
        for x in data.get("data", []):
            link = x.get("permalink_url")
            if x.get("id") and link and urlparse(link).scheme == "https":
                out.append({"id":x["id"],"title":(x.get("message") or "New Facebook Page post")[:180],"url":link,"description":""})
        return out

    async def add_source(self, chat_id, platform, source_id):
        source_id = self.validate_source(platform, source_id)
        latest = await self.fetch_latest(platform, source_id)
        if not latest: raise ValueError("ഈ source-ൽ posts കണ്ടെത്തിയില്ല.")
        async with aiosqlite.connect(self.database_path) as db:
            cur = await db.execute("SELECT value FROM plugin_settings WHERE chat_id=? AND plugin='sm_feed' AND setting='enabled'", (chat_id,))
            setting = await cur.fetchone()
            enabled = 0 if setting and setting[0] == "false" else 1
            await db.execute("""INSERT INTO sm_feed_sources(chat_id,platform,source_id,last_item_id,enabled) VALUES(?,?,?,?,?)
                ON CONFLICT(chat_id,platform,source_id) DO UPDATE SET enabled=excluded.enabled""",(chat_id,platform,source_id,latest[0]["id"],enabled))
            await db.commit()

    async def remove_source(self, chat_id, platform, source_id):
        async with aiosqlite.connect(self.database_path) as db:
            cur = await db.execute("DELETE FROM sm_feed_sources WHERE chat_id=? AND platform=? AND source_id=?",(chat_id,platform,source_id))
            await db.commit()
            return cur.rowcount > 0

    async def set_enabled(self, chat_id, enabled):
        async with aiosqlite.connect(self.database_path) as db:
            await db.execute("""INSERT INTO plugin_settings(chat_id,plugin,setting,value) VALUES(?,'sm_feed','enabled',?)
                ON CONFLICT(chat_id,plugin,setting) DO UPDATE SET value=excluded.value""",(chat_id,"true" if enabled else "false"))
            await db.execute("UPDATE sm_feed_sources SET enabled=? WHERE chat_id=?",(1 if enabled else 0,chat_id))
            await db.commit()

    async def list_sources(self, chat_id):
        async with aiosqlite.connect(self.database_path) as db:
            cur = await db.execute("SELECT platform,source_id,enabled FROM sm_feed_sources WHERE chat_id=? ORDER BY platform,source_id",(chat_id,))
            return await cur.fetchall()

    async def poll_once(self):
        async with aiosqlite.connect(self.database_path) as db:
            cur = await db.execute("SELECT chat_id,platform,source_id,last_item_id FROM sm_feed_sources WHERE enabled=1")
            rows = await cur.fetchall()
        # A source may be subscribed in many groups. Fetch it once per poll cycle
        # so YouTube quota and Meta API traffic do not multiply by group count.
        latest_by_source = {}
        for chat_id, platform, source_id, last_id in rows:
            try:
                source_key = (platform, source_id)
                if source_key not in latest_by_source:
                    try:
                        latest_by_source[source_key] = await self.fetch_latest(platform, source_id)
                    except Exception as fetch_error:
                        latest_by_source[source_key] = fetch_error
                entries = latest_by_source[source_key]
                if isinstance(entries, Exception):
                    raise entries
                fresh = []
                for entry in entries:
                    if entry["id"] == last_id: break
                    fresh.append(entry)
                for item in reversed(fresh[:5]):
                    label = {"youtube":"▶️ YouTube","instagram":"📸 Instagram","facebook":"📘 Facebook"}[platform]
                    title, url = html.escape(item["title"]), html.escape(item["url"], quote=True)
                    desc = html.escape(item.get("description","")[:240])
                    text = f'{label}\n<b>{title}</b>' + (f'\n{desc}' if desc else '') + f'\n<a href="{url}">Open post</a>'
                    await self.bot.send_message(int(chat_id), text, disable_web_page_preview=False)
                if entries and fresh:
                    async with aiosqlite.connect(self.database_path) as db:
                        await db.execute("UPDATE sm_feed_sources SET last_item_id=? WHERE chat_id=? AND platform=? AND source_id=?",(entries[0]["id"],chat_id,platform,source_id))
                        await db.commit()
            except Exception:
                log.exception("SM Feed poll failed platform=%s source=%s chat=%s",platform,source_id,chat_id)

    async def _run(self):
        while True:
            try: await self.poll_once()
            except asyncio.CancelledError: raise
            except Exception: log.exception("SM Feed scheduler failed")
            await asyncio.sleep(POLL_SECONDS)
