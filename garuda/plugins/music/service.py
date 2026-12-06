from __future__ import annotations

import asyncio
import html
import logging
import os
import random
import re
import shlex
import time
import tempfile
from urllib.parse import parse_qs, urlparse
from pathlib import Path
from typing import Any

import aiohttp
import aiofiles
from pyrogram import Client

from pyrogram.raw.functions.phone import CreateGroupCall
from pytgcalls import PyTgCalls, filters
from pytgcalls.exceptions import NoActiveGroupCall
from pytgcalls.types import AudioQuality, MediaStream, StreamEnded, VideoQuality

from py_yt import VideosSearch
from aiogram.types import FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup

log = logging.getLogger(__name__)


class MusicService:
    """GARUDA music engine using the same Shruthi API contract as ShizuMusic."""

    def __init__(self, settings: Any):
        self.settings = settings
        self.client: Client | None = None
        self.calls: PyTgCalls | None = None
        self.bot: Any | None = None
        self.queues: dict[int, list[dict]] = {}
        self.playing: set[int] = set()
        self.generations: dict[int, int] = {}
        self.locks: dict[int, asyncio.Lock] = {}
        self.download_dir = Path(settings.music_download_dir)
        self.api_url = getattr(settings, "shruthi_api_url", "https://api.shrutibots.in").rstrip("/")
        self.api_key = getattr(settings, "shruthi_api_key", None)
        self._cache: dict[str, str] = {}
        self._prefetch_tasks: dict[str, asyncio.Task] = {}
        self._ignore_stream_end_until: dict[int, float] = {}
        self.current_songs: dict[int, dict] = {}
        self.current_radio: dict[int, dict] = {}
        self.live_streams: dict[int, dict] = {}
        self.radio_return: dict[int, dict] = {}
        self.player_messages: dict[int, Any] = {}
        self._player_tasks: dict[int, asyncio.Task] = {}
        self._empty_queue_tasks: dict[int, asyncio.Task] = {}
        self._play_started_at: dict[int, float] = {}
        self._paused_at: dict[int, float] = {}
        self._position_offset: dict[int, float] = {}

    async def start(self) -> None:
        if not self.settings.music_user_client_configured:
            log.warning("Music disabled: Pyrogram API_ID/API_HASH/StringSession are not configured.")
            return
        if not self.api_key:
            log.warning("Music downloads/playback disabled: SHRUTHI_API_KEY is not configured; MTProto client will still start for VC Guard.")
        self.download_dir.mkdir(parents=True, exist_ok=True)
        self.client = Client(
            "garuda_music_assistant",
            api_id=self.settings.pyrogram_api_id,
            api_hash=self.settings.pyrogram_api_hash,
            session_string=self.settings.pyrogram_session_string,
            in_memory=True,
        )
        await self.client.start()
        self.calls = PyTgCalls(self.client)
        self.calls.on_update(filters.stream_end())(self._on_stream_end)
        await self.calls.start()
        log.info("GARUDA Music assistant and PyTgCalls started.")

    async def stop(self) -> None:
        tasks = list(self._prefetch_tasks.values()) + list(self._player_tasks.values()) + list(self._empty_queue_tasks.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._prefetch_tasks.clear()
        self._player_tasks.clear()
        self._empty_queue_tasks.clear()
        if self.calls:
            # PyTgCalls 2.x has no global stop() method. Leave each active
            # voice chat, then stop its underlying MTProto client below.
            for chat_id in tuple(self.playing):
                try:
                    await self.calls.leave_call(chat_id)
                except Exception:
                    log.exception("Error leaving voice chat %s during shutdown", chat_id)
            self.playing.clear()
        if self.client:
            try:
                await self.client.stop()
            except Exception:
                log.exception("Error stopping Pyrogram assistant")

    @staticmethod
    def video_id(url: str) -> str:
        """Accept only a YouTube video ID or a supported YouTube watch URL."""
        value = url.strip()
        if re.fullmatch(r"[A-Za-z0-9_-]{11}", value):
            return value

        parsed = urlparse(value if "://" in value else f"https://{value}")
        host = (parsed.hostname or "").lower().rstrip(".")
        allowed_hosts = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}
        if host not in allowed_hosts:
            raise ValueError("Only YouTube video links are supported.")

        video_id = ""
        if host == "youtu.be":
            video_id = parsed.path.strip("/").split("/", 1)[0]
        elif parsed.path.startswith("/watch"):
            video_id = parse_qs(parsed.query).get("v", [""])[0]
        elif parsed.path.startswith(("/shorts/", "/live/", "/embed/")):
            video_id = parsed.path.split("/", 2)[2] if len(parsed.path.split("/", 2)) > 2 else ""

        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
            raise ValueError("Invalid YouTube video ID or URL.")
        return video_id

    def _extract_video_info_sync(self, url: str, video_id: str) -> dict:
        """Read YouTube metadata without downloading the media."""
        import yt_dlp

        options = {
            "quiet": True, "no_warnings": True, "noplaylist": True,
            "skip_download": True, "socket_timeout": 15, "retries": 1,
            "js_runtimes": {"deno": {}},
        }
        try:
            with yt_dlp.YoutubeDL(options) as downloader:
                info = downloader.extract_info(url, download=False) or {}
        except Exception as exc:
            # Metadata lookup must not prevent a valid URL from being queued.
            log.warning("YouTube metadata lookup failed for %s: %s", video_id, exc)
            info = {}

        seconds = int(info.get("duration") or 0)
        if seconds >= 3600:
            duration = f"{seconds // 3600}:{(seconds % 3600) // 60:02d}:{seconds % 60:02d}"
        elif seconds:
            duration = f"{seconds // 60}:{seconds % 60:02d}"
        else:
            duration = "Unknown"
        thumbnails = info.get("thumbnails") or []
        thumbnail = (thumbnails[-1].get("url") if thumbnails else None) or info.get("thumbnail") or ""
        return {
            "url": url,
            "title": info.get("title") or f"YouTube video {video_id}",
            "duration": duration,
            "thumbnail": thumbnail.split("?")[0] if thumbnail else "",
            "video": False,
            "source": "youtube",
        }

    async def search(self, query: str) -> dict:
        value = query.strip()
        try:
            video_id = self.video_id(value)
        except ValueError:
            video_id = None
        if video_id:
            source_url = value if "://" in value else f"https://www.youtube.com/watch?v={video_id}"
            return await asyncio.to_thread(self._extract_video_info_sync, source_url, video_id)

        result = await VideosSearch(value, limit=1).next()
        rows = result.get("result") or []
        if not rows:
            raise ValueError("YouTube-ൽ പാട്ട് കണ്ടെത്താനായില്ല.")
        item = rows[0]
        return {
            "url": item.get("link") or f"https://www.youtube.com/watch?v={item['id']}",
            "title": item.get("title") or "Unknown title",
            "duration": item.get("duration") or "Unknown",
            "thumbnail": (item.get("thumbnails") or [{}])[0].get("url", "").split("?")[0],
            "video": False,
            "source": "youtube",
        }

    def _download_with_ytdlp(self, url: str, kind: str, video_id: str) -> str:
        """Download directly with yt-dlp when the Shruthi API is unavailable."""
        import yt_dlp

        self.download_dir.mkdir(parents=True, exist_ok=True)
        options: dict[str, Any] = {
            "outtmpl": str(self.download_dir / f"{video_id}.%(ext)s"),
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "overwrites": True,
            "retries": 2,
            "fragment_retries": 2,
            "socket_timeout": 30,
            "js_runtimes": {"deno": {}},
        }
        if kind == "video":
            # /gplay and /vplay need a Telegram-compatible MP4 container.
            options.update({
                "format": "best[ext=mp4]/bestvideo*+bestaudio/best[ext=mp4]",
                "merge_output_format": "mp4",
            })
        else:
            # Do not pin audio to m4a: YouTube may only expose webm/opus
            # for a particular video or authenticated session.
            options["format"] = "bestaudio/best"

        # YOUTUBE_COOKIES contains a Netscape-format export stored as a
        # Railway secret. yt-dlp needs a cookie file, so create a short-lived
        # owner-only file and remove it even if the download fails.
        cookie_text = getattr(self.settings, "youtube_cookies", None)
        cookie_path: str | None = None
        try:
            if cookie_text and cookie_text.strip():
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    encoding="utf-8",
                    newline="",
                    prefix=".yt-cookies-",
                    suffix=".txt",
                    dir=self.download_dir,
                    delete=False,
                ) as cookie_file:
                    cookie_file.write(cookie_text.strip() + "\n")
                    cookie_path = cookie_file.name
                os.chmod(cookie_path, 0o600)
                options["cookiefile"] = cookie_path

            with yt_dlp.YoutubeDL(options) as downloader:
                downloader.download([url])
        finally:
            if cookie_path:
                try:
                    os.unlink(cookie_path)
                except FileNotFoundError:
                    pass

        allowed = {".mp4"} if kind == "video" else {".m4a", ".mp3", ".opus", ".webm", ".ogg"}
        candidates = [
            path for path in self.download_dir.glob(f"{video_id}.*")
            if path.is_file() and path.suffix.lower() in allowed and path.stat().st_size > 0
        ]
        if not candidates:
            raise RuntimeError("yt-dlp completed but did not produce a usable media file.")
        result = max(candidates, key=lambda path: path.stat().st_mtime)
        return str(result)

    async def _download(self, url: str, kind: str) -> str:
        vid = self.video_id(url)
        cache_key = f"{kind}:{vid}"
        cached = self._cache.get(cache_key)
        if cached and Path(cached).is_file() and Path(cached).stat().st_size:
            return cached

        extension = "mp3" if kind == "audio" else "mp4"
        final_path = self.download_dir / f"{vid}.{extension}"
        if final_path.is_file() and final_path.stat().st_size:
            self._cache[cache_key] = str(final_path)
            return str(final_path)

        failures: list[str] = []
        if self.api_key:
            # Keep the fast path bounded. A chain of dead API mirrors used to
            # stall the first song for several minutes before yt-dlp could run.
            api_hosts = [self.api_url, "https://api.shrutibots.in"]
            hosts = list(dict.fromkeys(host.rstrip("/") for host in api_hosts if host))
            temp_path = final_path.with_name(
                f"{final_path.name}.{os.getpid()}.{id(asyncio.current_task())}.part"
            )
            timeout = aiohttp.ClientTimeout(total=35, connect=5, sock_read=15)

            for index, host in enumerate(hosts):
                endpoint = f"{host}/download"
                try:
                    async with aiohttp.ClientSession(timeout=timeout) as session:
                        async with session.get(
                            endpoint,
                            params={"url": vid, "type": kind, "api_key": self.api_key},
                        ) as response:
                            if response.status != 200:
                                body = (await response.text())[:300]
                                failures.append(f"{host}: HTTP {response.status} ({body})")
                                if response.status in {400, 401, 403, 404, 422, 429}:
                                    log.warning(
                                        "Shruthi API returned HTTP %s; trying direct downloader fallback",
                                        response.status,
                                    )
                                    break
                                continue

                            content_type = response.headers.get("Content-Type", "").lower()
                            if "json" in content_type:
                                body = (await response.text())[:300]
                                failures.append(f"{host}: returned JSON ({body})")
                                continue

                            async with aiofiles.open(temp_path, "wb") as output:
                                async for chunk in response.content.iter_chunked(131072):
                                    await output.write(chunk)

                    if temp_path.is_file() and temp_path.stat().st_size:
                        os.replace(temp_path, final_path)
                        self._cache[cache_key] = str(final_path)
                        log.info("Music download succeeded using Shruthi API host %s", host)
                        return str(final_path)
                    failures.append(f"{host}: returned an empty media file")
                except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as exc:
                    failures.append(f"{host}: {type(exc).__name__}: {str(exc)[:160]}")
                finally:
                    temp_path.unlink(missing_ok=True)

        else:
            failures.append("SHRUTHI_API_KEY is not configured; skipping Shruthi API")

        # Do not make playback depend on a third-party API being online.
        try:
            log.warning("Shruthi download unavailable; falling back to yt-dlp for %s", vid)
            downloaded = await asyncio.to_thread(
                self._download_with_ytdlp, url, kind, vid
            )
            self._cache[cache_key] = downloaded
            log.info("Music download succeeded using yt-dlp fallback: %s", downloaded)
            return downloaded
        except Exception as exc:
            failures.append(f"yt-dlp: {type(exc).__name__}: {str(exc)[:300]}")

        detail = " | ".join(failures[-5:])
        raise RuntimeError(
            "All music download methods failed. Shruthi API may be unavailable and "
            "the direct YouTube fallback could not download this track. "
            f"Details: {detail[:900]}"
        ) from None

    async def resolve(self, song: dict) -> str:
        """Resolve a downloadable file for explicit download workflows only."""
        local_path = song.get("local_path")
        if local_path:
            path = Path(local_path)
            if not path.is_file() or not path.stat().st_size:
                raise RuntimeError("Telegram audio file is no longer available.")
            return str(path)
        media_kind = "video" if song.get("video") or song.get("group_video") else "audio"
        return await self._download(song["url"], media_kind)

    def _resolve_youtube_stream_sync(self, url: str, video_mode: bool) -> dict:
        """Extract a temporary direct media URL; never download the media bytes."""
        from yt_dlp import YoutubeDL

        options = {
            "format": (
                "best[acodec!=none][vcodec!=none]/best"
                if video_mode else "bestaudio/best[acodec!=none]"
            ),
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "skip_download": True,
            "socket_timeout": 15,
            "retries": 1,
            "js_runtimes": {"deno": {}},
        }
        cookie_text = getattr(self.settings, "youtube_cookies", None)
        cookie_path: str | None = None
        try:
            if cookie_text and cookie_text.strip():
                self.download_dir.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(
                    mode="w", encoding="utf-8", newline="",
                    prefix=".yt-stream-cookies-", suffix=".txt",
                    dir=self.download_dir, delete=False,
                ) as cookie_file:
                    cookie_file.write(cookie_text.strip() + "\n")
                    cookie_path = cookie_file.name
                os.chmod(cookie_path, 0o600)
                options["cookiefile"] = cookie_path

            with YoutubeDL(options) as downloader:
                info = downloader.extract_info(url, download=False)
        finally:
            if cookie_path:
                try:
                    os.unlink(cookie_path)
                except FileNotFoundError:
                    pass

        if not info:
            raise RuntimeError("YouTube-ൽ playable stream കണ്ടെത്താനായില്ല.")
        selected = info
        media_url = info.get("url")
        if not media_url:
            formats = [
                item for item in (info.get("formats") or [])
                if item.get("url") and item.get("acodec") not in (None, "none")
            ]
            if video_mode:
                formats = [item for item in formats if item.get("vcodec") not in (None, "none")]
            if not formats:
                raise RuntimeError(
                    "ഈ YouTube വീഡിയോയ്ക്ക് ആവശ്യമായ direct "
                    + ("audio/video" if video_mode else "audio")
                    + " stream ലഭ്യമല്ല."
                )
            selected = max(
                formats,
                key=lambda item: (
                    item.get("height") or 0 if video_mode else item.get("abr") or 0,
                    item.get("tbr") or 0,
                ),
            )
            media_url = selected["url"]

        headers = selected.get("http_headers") or info.get("http_headers") or {}
        # FFmpeg's -headers option needs CRLF-terminated HTTP header lines.
        safe_headers = {
            str(key): str(value).replace("\r", "").replace("\n", "")
            for key, value in headers.items()
            if str(key).lower() not in {"host", "content-length"}
        }
        return {
            "url": media_url,
            "headers": safe_headers,
            "title": info.get("title") or "YouTube stream",
            "video_mode": video_mode,
        }

    async def resolve_stream(self, song: dict) -> dict:
        """Resolve direct YouTube stream URLs for VC playback without downloading."""
        if song.get("local_path"):
            path = Path(song["local_path"])
            if not path.is_file() or not path.stat().st_size:
                raise RuntimeError("Telegram audio file is no longer available.")
            return {"url": str(path), "headers": {}, "local": True}
        if song.get("group_video"):
            # /gplay must still upload a native Telegram video into the group.
            path = await self.resolve(song)
            return {"url": path, "headers": {}, "local": True}
        try:
            return await asyncio.to_thread(
                self._resolve_youtube_stream_sync, song["url"], bool(song.get("video"))
            )
        except Exception as exc:
            raise RuntimeError(
                "YouTube direct streaming resolve failed. "
                "Check YOUTUBE_COOKIES / YouTube availability and try again. "
                f"{type(exc).__name__}: {str(exc)[:260]}"
            ) from None

    async def enqueue(self, chat_id: int, song: dict) -> int:
        self._cancel_empty_queue(chat_id)
        if chat_id in self.live_streams:
            # A requested song takes priority over a live stream; radio alone is auto-resumed.
            self._ignore_stream_end_until[chat_id] = float("inf")
            self.live_streams.pop(chat_id, None)
            self.playing.discard(chat_id)
        if chat_id in self.current_radio:
            # Ignore a delayed end event from the replaced live radio stream.
            self._ignore_stream_end_until[chat_id] = float("inf")
            self.radio_return[chat_id] = self.current_radio.pop(chat_id)
            self.playing.discard(chat_id)
        queue = self.queues.setdefault(chat_id, [])
        if len(queue) >= 20:
            raise ValueError("Music queue full ആണ്. പരമാവധി 20 tracks മാത്രം.")
        queue.append(song)
        if chat_id not in self.playing:
            await self.play_next(chat_id)
        await self._update_player(chat_id)
        return len(queue)

    async def _ensure_voice_chat(self, chat_id: int) -> None:
        if not self.client:
            raise RuntimeError("Music assistant is not configured.")
        chat = await self.client.get_chat(chat_id)
        try:
            await self.client.invoke(
                CreateGroupCall(
                    peer=await self.client.resolve_peer(chat.id),
                    random_id=random.randint(10000, 999999),
                )
            )
            await asyncio.sleep(1.5)
        except Exception as exc:
            error = str(exc).lower()
            if "already" not in error and "groupcall_already_started" not in error:
                raise


    @staticmethod
    def _build_live_stream(stream_url: str, mode: str) -> MediaStream:
        """Build an audio-only or audio+video PyTgCalls stream from one live URL."""
        if mode == "video":
            return MediaStream(
                stream_url,
                audio_parameters=AudioQuality.HIGH,
                video_parameters=VideoQuality.HD_720p,
            )
        return MediaStream(
            stream_url,
            audio_parameters=AudioQuality.HIGH,
            video_flags=MediaStream.Flags.IGNORE,
        )

    def _extract_live_stream_sync(self, source_url: str) -> dict:
        """Resolve a live-page URL, using optional Railway YouTube cookies."""
        from yt_dlp import YoutubeDL

        options = {
            "format": "best[acodec!=none][vcodec!=none]/best",
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "socket_timeout": 25,
            "retries": 2,
            "js_runtimes": {"deno": {}},
        }

        # Railway cannot use --cookies-from-browser because no browser profile
        # exists in the container. Accept a Netscape-format cookie export from
        # the YOUTUBE_COOKIES secret and keep its temporary file private.
        cookie_text = getattr(self.settings, "youtube_cookies", None)
        cookie_path: str | None = None
        try:
            if cookie_text and cookie_text.strip():
                self.download_dir.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    encoding="utf-8",
                    newline="",
                    prefix=".yt-live-cookies-",
                    suffix=".txt",
                    dir=self.download_dir,
                    delete=False,
                ) as cookie_file:
                    cookie_file.write(cookie_text.strip() + "\n")
                    cookie_path = cookie_file.name
                os.chmod(cookie_path, 0o600)
                options["cookiefile"] = cookie_path

            with YoutubeDL(options) as downloader:
                info = downloader.extract_info(source_url, download=False)
        finally:
            if cookie_path:
                try:
                    os.unlink(cookie_path)
                except FileNotFoundError:
                    pass

        if not info:
            raise RuntimeError("ഈ URL-ൽ playable live stream കണ്ടെത്താനായില്ല.")
        media_url = info.get("url")
        selected = info
        if not media_url:
            formats = [
                item for item in (info.get("formats") or [])
                if item.get("url") and item.get("acodec") not in (None, "none")
            ]
            muxed = [item for item in formats if item.get("vcodec") not in (None, "none")]
            candidates = muxed or formats
            if not candidates:
                raise RuntimeError("ഈ live source-ൽ playable audio/video format ലഭ്യമല്ല.")
            selected = max(candidates, key=lambda item: (item.get("height") or 0, item.get("tbr") or 0))
            media_url = selected["url"]
        has_video = selected.get("vcodec") not in (None, "none")
        if selected is info and info.get("formats"):
            has_video = has_video or any(
                item.get("vcodec") not in (None, "none") and item.get("acodec") not in (None, "none")
                for item in info["formats"]
            )
        return {
            "url": media_url,
            "title": info.get("title") or info.get("fulltitle") or "Live Stream",
            "has_video": bool(has_video),
        }

    async def resolve_live_stream(self, source_url: str) -> dict:
        parsed = urlparse(source_url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("Valid public HTTP(S) live-stream URL നൽകുക.")
        path = parsed.path.lower()
        direct_extensions = (".m3u8", ".mpd", ".mp4", ".m4v", ".webm", ".ts", ".mp3", ".aac", ".ogg", ".m4a")
        if path.endswith(direct_extensions):
            audio_only = path.endswith((".mp3", ".aac", ".ogg", ".m4a"))
            return {"url": source_url, "title": parsed.hostname, "has_video": not audio_only}
        return await asyncio.to_thread(self._extract_live_stream_sync, source_url)

    async def play_live_stream(self, chat_id: int, stream: dict) -> None:
        """Start a live stream in video mode; the player can switch to audio."""
        if not self.calls:
            raise RuntimeError("Music assistant is not running.")
        if not stream.get("has_video"):
            raise RuntimeError("ഈ live source audio-only ആണ്; video mode ലഭ്യമല്ല.")
        self._cancel_empty_queue(chat_id)
        self._stop_player_refresh(chat_id)
        self.generations[chat_id] = self.generations.get(chat_id, 0) + 1
        self._ignore_stream_end_until[chat_id] = float("inf")
        self.queues.pop(chat_id, None)
        self.current_songs.pop(chat_id, None)
        self.current_radio.pop(chat_id, None)
        self.radio_return.pop(chat_id, None)
        live = {**stream, "mode": "video"}
        self.live_streams[chat_id] = live
        self.playing.add(chat_id)
        try:
            media = self._build_live_stream(live["url"], "video")
            try:
                await self.calls.play(chat_id, media)
            except NoActiveGroupCall:
                await self._ensure_voice_chat(chat_id)
                await self.calls.play(chat_id, media)
            self._ignore_stream_end_until[chat_id] = time.monotonic() + 3.0
            await self._update_player(chat_id)
            log.info("Live stream started in %s: %s", chat_id, live.get("title"))
        except Exception:
            self.live_streams.pop(chat_id, None)
            self.playing.discard(chat_id)
            raise

    async def toggle_live_stream_mode(self, chat_id: int) -> str:
        live = self.live_streams.get(chat_id)
        if not live or not self.calls:
            raise RuntimeError("ഈ group-ൽ live stream play ചെയ്യുന്നില്ല.")
        target = "audio" if live.get("mode") == "video" else "video"
        if target == "video" and not live.get("has_video"):
            raise RuntimeError("ഈ live source-ൽ video track ലഭ്യമല്ല.")
        await self.calls.play(chat_id, self._build_live_stream(live["url"], target))
        self._ignore_stream_end_until[chat_id] = time.monotonic() + 3.0
        live["mode"] = target
        await self._update_player(chat_id)
        return target

    @staticmethod
    def _build_stream(media_path: str, song: dict) -> MediaStream:
        """Build a direct-URL audio/video stream, with request headers and seek."""
        headers = song.get("_stream_headers") or {}
        header_blob = "".join(f"{key}: {value}\r\n" for key, value in headers.items())
        parameters: list[str] = []
        if header_blob:
            parameters.extend(["-headers", shlex.quote(header_blob)])
        seek = max(0.0, float(song.get("_seek_seconds") or 0.0))
        if seek > 0.05:
            parameters.extend(["-ss", f"{seek:.3f}"])
        extra = {"ffmpeg_parameters": " ".join(parameters)} if parameters else {}
        source = song.get("_stream_url") or media_path
        if song.get("video"):
            return MediaStream(
                source,
                audio_parameters=AudioQuality.HIGH,
                video_parameters=VideoQuality.HD_720p,
                **extra,
            )
        return MediaStream(
            source,
            audio_parameters=AudioQuality.HIGH,
            video_flags=MediaStream.Flags.IGNORE,
            **extra,
        )

    MAX_GROUP_VIDEO_BYTES = 49 * 1024 * 1024

    async def _make_silent_group_video(self, media_path: str) -> str:
        """Create a muted, Telegram-friendly MP4 while preserving the source for VC audio."""
        source = Path(media_path)
        output = source.with_name(f"{source.stem}.silent.mp4")
        if output.is_file() and output.stat().st_size:
            return str(output)

        process = await asyncio.create_subprocess_exec(
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(source),
            "-map", "0:v:0", "-an",
            "-vf", "scale='min(1280,iw)':-2",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "27",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            str(output),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            _, stderr = await asyncio.wait_for(process.communicate(), timeout=900)
        except asyncio.TimeoutError:
            process.kill()
            await process.communicate()
            output.unlink(missing_ok=True)
            raise RuntimeError("Muted video conversion timed out (15 minutes).")

        if process.returncode != 0 or not output.is_file() or not output.stat().st_size:
            output.unlink(missing_ok=True)
            detail = (stderr or b"").decode("utf-8", "replace")[-500:]
            raise RuntimeError(f"Muted video conversion failed: {detail}")

        size = output.stat().st_size
        if size > self.MAX_GROUP_VIDEO_BYTES:
            output.unlink(missing_ok=True)
            raise RuntimeError(
                "Muted video is still larger than Telegram Bot API's 50 MB upload limit. "
                "Try a shorter/lower-resolution video."
            )
        log.info("Created silent group video: %s (%.1f MiB)", output, size / (1024 * 1024))
        return str(output)

    async def _send_group_video(self, chat_id: int, media_path: str, song: dict) -> None:
        """Send a silent native Telegram video reply from GARUDA Bot (not the userbot)."""
        if not self.bot:
            raise RuntimeError("GARUDA Bot API is not attached; cannot send the group video.")
        silent_path = await self._make_silent_group_video(media_path)
        await self.bot.send_video(
            chat_id=chat_id,
            video=FSInputFile(silent_path),
            caption=f"🎞️ {str(song.get('title', 'GARUDA Video'))[:900]}",
            supports_streaming=True,
            reply_to_message_id=song.get("reply_to_message_id"),
        )

    async def play_next(self, chat_id: int) -> None:
        lock = self.locks.setdefault(chat_id, asyncio.Lock())
        async with lock:
            if chat_id in self.playing:
                return
            queue = self.queues.get(chat_id) or []
            if not queue:
                self.queues.pop(chat_id, None)
                if chat_id in self.radio_return:
                    await self._resume_radio(chat_id)
                else:
                    self._schedule_empty_queue_exit(chat_id)
                await self._update_player(chat_id)
                return
            if not self.calls:
                raise RuntimeError("Music assistant is not configured. Set Pyrogram StringSession and Shruthi API key.")
            song = queue[0]
            generation = self.generations.get(chat_id, 0)
            self.playing.add(chat_id)
            try:
                resolved = await self.resolve_stream(song)
                if self.generations.get(chat_id, 0) != generation or not queue or queue[0] is not song:
                    self.playing.discard(chat_id)
                    return
                media_path = resolved["url"]
                song["_stream_url"] = resolved["url"]
                song["_stream_headers"] = resolved.get("headers") or {}
                if song.get("group_video") and not song.get("_group_video_sent"):
                    await self._send_group_video(chat_id, media_path, song)
                    song["_group_video_sent"] = True

                stream = self._build_stream(media_path, song)
                try:
                    await self.calls.play(chat_id, stream)
                except NoActiveGroupCall:
                    await self._ensure_voice_chat(chat_id)
                    await self.calls.play(chat_id, stream)
                self._ignore_stream_end_until[chat_id] = time.monotonic() + 3.0
                song["file_path"] = media_path
                song["status"] = "playing"
                self.current_songs[chat_id] = song
                self._play_started_at[chat_id] = time.monotonic()
                self._position_offset[chat_id] = 0.0
                self._paused_at.pop(chat_id, None)
                self._start_player_refresh(chat_id)
                await self._update_player(chat_id)
                log.info(
                    "Now playing in %s via direct %s stream: %s",
                    chat_id, "video" if song.get("video") else "audio", song.get("title")
                )
            except Exception:
                if queue and queue[0] is song:
                    queue.pop(0)
                self.playing.discard(chat_id)
                # Retry the remaining queue, resume a suspended radio station,
                # or schedule the empty-queue voice-chat exit after a failed track.
                asyncio.create_task(self._retry_queue(chat_id))
                raise


    def _schedule_alternate_media_prefetch(self, song: dict) -> None:
        """Warm the other YouTube media variant while the current track plays."""
        if song.get("local_path") or not song.get("url"):
            return
        alternate_kind = "audio" if song.get("video") else "video"
        try:
            video_id = self.video_id(song["url"])
        except ValueError:
            return
        key = f"{alternate_kind}:{video_id}"
        existing = self._prefetch_tasks.get(key)
        if existing and not existing.done():
            return

        async def _warm() -> None:
            try:
                await self._download(song["url"], alternate_kind)
                log.info("Preloaded %s variant for fast media switching: %s", alternate_kind, video_id)
            except Exception as exc:
                log.debug("Alternate media prefetch failed for %s: %s", video_id, exc)
            finally:
                self._prefetch_tasks.pop(key, None)

        self._prefetch_tasks[key] = asyncio.create_task(_warm())

    async def _retry_queue(self, chat_id: int) -> None:
        # play_next owns the per-chat lock; yield until the failed attempt releases it.
        await asyncio.sleep(0)
        try:
            await self.play_next(chat_id)
        except Exception:
            log.exception("Queued track also failed in %s", chat_id)

    async def _on_stream_end(self, _client: object, update: StreamEnded) -> None:
        chat_id = update.chat_id
        if time.monotonic() < self._ignore_stream_end_until.get(chat_id, 0.0):
            log.debug("Ignoring stale stream-end event after skip in %s", chat_id)
            return
        queue = self.queues.get(chat_id) or []
        if queue:
            finished = queue.pop(0)
            path = finished.get("file_path")
            if path:
                # Keep the disk cache; the next request can reuse this completed file.
                log.debug("Finished stream file retained in cache: %s", path)
        self.playing.discard(chat_id)
        self.current_songs.pop(chat_id, None)
        self.live_streams.pop(chat_id, None)
        self._play_started_at.pop(chat_id, None)
        self._paused_at.pop(chat_id, None)
        try:
            await self.play_next(chat_id)
        except Exception:
            log.exception("Unable to start next queued track in %s", chat_id)


    async def play_radio(self, chat_id: int, stream_url: str, station_name: str) -> None:
        """Start a station manually, replacing the current queue and playback."""
        if not self.calls:
            raise RuntimeError("Music assistant is not running.")
        self._cancel_empty_queue(chat_id)
        self._stop_player_refresh(chat_id)
        self.generations[chat_id] = self.generations.get(chat_id, 0) + 1
        self._ignore_stream_end_until[chat_id] = float("inf")
        self.queues.pop(chat_id, None)
        self.current_songs.pop(chat_id, None)
        self.radio_return.pop(chat_id, None)
        radio = {"url": stream_url, "name": station_name}
        self.current_radio[chat_id] = radio
        self.playing.add(chat_id)
        stream = MediaStream(
            stream_url,
            audio_parameters=AudioQuality.HIGH,
            video_flags=MediaStream.Flags.IGNORE,
        )
        try:
            try:
                await self.calls.play(chat_id, stream)
            except NoActiveGroupCall:
                await self._ensure_voice_chat(chat_id)
                await self.calls.play(chat_id, stream)
            self._ignore_stream_end_until[chat_id] = time.monotonic() + 3.0
            await self._update_player(chat_id)
            log.info("Radio started in %s: %s", chat_id, station_name)
        except Exception:
            self.playing.discard(chat_id)
            self.current_radio.pop(chat_id, None)
            raise

    async def stop_radio(self, chat_id: int) -> None:
        """Stop a live radio stream while keeping the userbot in the voice chat."""
        if not self.calls:
            raise RuntimeError("Music assistant is not running.")
        if chat_id not in self.current_radio:
            raise RuntimeError("Radio is not currently playing.")
        try:
            await self.calls.pause(chat_id)
        except NoActiveGroupCall:
            pass
        self.current_radio.pop(chat_id, None)
        self.radio_return.pop(chat_id, None)
        self.playing.discard(chat_id)
        self._ignore_stream_end_until[chat_id] = time.monotonic() + 3.0
        await self._update_player(chat_id)

    async def restart_current(self, chat_id: int) -> None:
        song = self.current_songs.get(chat_id)
        if not song or not self.calls:
            raise RuntimeError("No current song is available to play.")
        was_paused = chat_id in self._paused_at
        if not was_paused:
            await self.calls.pause(chat_id)
            self._paused_at[chat_id] = time.monotonic()
        try:
            resolved = await self.resolve_stream(song)
            media_path = resolved["url"]
            song["_stream_url"] = resolved["url"]
            song["_stream_headers"] = resolved.get("headers") or {}
            self._ignore_stream_end_until[chat_id] = time.monotonic() + 3.0
            await self.calls.play(chat_id, self._build_stream(media_path, song))
        except Exception:
            if not was_paused:
                try:
                    await self.calls.resume(chat_id)
                except Exception:
                    log.exception("Could not resume playback after restart failed in %s", chat_id)
                self._paused_at.pop(chat_id, None)
                self._play_started_at[chat_id] = time.monotonic()
            raise
        song["file_path"] = media_path
        self._play_started_at[chat_id] = time.monotonic()
        self._position_offset[chat_id] = 0.0
        self._paused_at.pop(chat_id, None)
        await self._update_player(chat_id)

    async def pause(self, chat_id: int) -> None:
        if not self.calls:
            raise RuntimeError("Music assistant is not running.")
        await self.calls.pause(chat_id)
        self._paused_at[chat_id] = time.monotonic()
        await self._update_player(chat_id)

    async def resume(self, chat_id: int) -> None:
        if not self.calls:
            raise RuntimeError("Music assistant is not running.")
        await self.calls.resume(chat_id)
        paused_at = self._paused_at.pop(chat_id, None)
        if paused_at is not None:
            self._position_offset[chat_id] = self._position_offset.get(chat_id, 0.0) + max(
                0.0, paused_at - self._play_started_at.get(chat_id, paused_at)
            )
            self._play_started_at[chat_id] = time.monotonic()
        await self._update_player(chat_id)

    async def skip(self, chat_id: int) -> None:
        if not self.calls:
            raise RuntimeError("Music assistant is not running.")
        queue = self.queues.get(chat_id) or []
        if not queue:
            raise RuntimeError("Queue is empty.")
        self.generations[chat_id] = self.generations.get(chat_id, 0) + 1
        self._ignore_stream_end_until[chat_id] = time.monotonic() + 2.5
        queue.pop(0)
        self.playing.discard(chat_id)
        if queue:
            # Replace the current stream directly, as ShizuMusic does.
            await self.play_next(chat_id)
        else:
            self.queues.pop(chat_id, None)
            self.playing.discard(chat_id)
            await self.play_next(chat_id)
        await self._update_player(chat_id)

    async def stop_chat(self, chat_id: int) -> None:
        self.generations[chat_id] = self.generations.get(chat_id, 0) + 1
        self._ignore_stream_end_until[chat_id] = time.monotonic() + 3.0
        self._cancel_empty_queue(chat_id)
        self._stop_player_refresh(chat_id)
        if self.calls:
            try:
                await self.calls.leave_call(chat_id)
            except NoActiveGroupCall:
                pass
        self.queues.pop(chat_id, None)
        self.current_songs.pop(chat_id, None)
        self.current_radio.pop(chat_id, None)
        self.live_streams.pop(chat_id, None)
        self.radio_return.pop(chat_id, None)
        self.playing.discard(chat_id)
        await self._delete_player(chat_id)


    def _cancel_empty_queue(self, chat_id: int) -> None:
        task = self._empty_queue_tasks.pop(chat_id, None)
        if task and not task.done():
            task.cancel()

    def _schedule_empty_queue_exit(self, chat_id: int) -> None:
        self._cancel_empty_queue(chat_id)
        timeout = max(0, int(getattr(self.settings, "music_empty_queue_timeout", 60)))
        if timeout == 0:
            asyncio.create_task(self._leave_after_empty_queue(chat_id, 0))
            return
        self._empty_queue_tasks[chat_id] = asyncio.create_task(
            self._leave_after_empty_queue(chat_id, timeout)
        )

    async def _leave_after_empty_queue(self, chat_id: int, timeout: int) -> None:
        try:
            if timeout:
                await asyncio.sleep(timeout)
            if self.queues.get(chat_id) or chat_id in self.current_radio or chat_id in self.radio_return:
                return
            if self.calls:
                try:
                    await self.calls.leave_call(chat_id)
                except NoActiveGroupCall:
                    pass
            self.playing.discard(chat_id)
            self._stop_player_refresh(chat_id)
            await self._delete_player(chat_id)
        except asyncio.CancelledError:
            raise
        finally:
            if self._empty_queue_tasks.get(chat_id) is asyncio.current_task():
                self._empty_queue_tasks.pop(chat_id, None)

    async def _resume_radio(self, chat_id: int) -> None:
        radio = self.radio_return.pop(chat_id, None)
        if not radio or not self.calls:
            return
        stream = MediaStream(
            radio["url"],
            audio_parameters=AudioQuality.HIGH,
            video_flags=MediaStream.Flags.IGNORE,
        )
        try:
            await self.calls.play(chat_id, stream)
        except NoActiveGroupCall:
            await self._ensure_voice_chat(chat_id)
            await self.calls.play(chat_id, stream)
        self._ignore_stream_end_until[chat_id] = time.monotonic() + 3.0
        self.current_radio[chat_id] = radio
        self.playing.add(chat_id)
        self.current_songs.pop(chat_id, None)
        self._stop_player_refresh(chat_id)
        await self._update_player(chat_id)
        log.info("Resumed radio in %s after queued songs finished: %s", chat_id, radio["name"])

    def _current_position(self, chat_id: int) -> float:
        """Return elapsed media time, including any previously preserved offset."""
        position = self._position_offset.get(chat_id, 0.0)
        started = self._play_started_at.get(chat_id)
        if started is not None:
            end = self._paused_at.get(chat_id, time.monotonic())
            position += max(0.0, end - started)
        duration = self._duration_seconds((self.current_songs.get(chat_id) or {}).get("duration", ""))
        return min(position, float(duration)) if duration else position

    async def toggle_current_media_mode(self, chat_id: int) -> str:
        """Switch YouTube audio/video mode while seeking to the current position."""
        song = self.current_songs.get(chat_id)
        if not song or not self.calls:
            raise RuntimeError("No current song is available to switch media mode.")
        if song.get("local_path") or not song.get("url"):
            raise RuntimeError("Telegram audio files support audio playback only.")

        target_video = not bool(song.get("video"))
        was_paused = chat_id in self._paused_at
        position = self._current_position(chat_id)
        if not was_paused:
            await self.calls.pause(chat_id)
            self._paused_at[chat_id] = time.monotonic()

        switched_song = dict(song)
        switched_song["video"] = target_video
        switched_song["_seek_seconds"] = position
        try:
            # Refresh the expiring direct URL for the selected rendition; no
            # media file is downloaded during an Audio ↔ Video switch.
            resolved = await self.resolve_stream(switched_song)
            media_path = resolved["url"]
            switched_song["_stream_url"] = resolved["url"]
            switched_song["_stream_headers"] = resolved.get("headers") or {}
            self._ignore_stream_end_until[chat_id] = time.monotonic() + 3.0
            await self.calls.play(chat_id, self._build_stream(media_path, switched_song))
            if was_paused:
                await self.calls.pause(chat_id)
        except Exception:
            if not was_paused:
                try:
                    await self.calls.resume(chat_id)
                except Exception:
                    log.exception("Could not resume playback after media-mode switch failed in %s", chat_id)
                self._paused_at.pop(chat_id, None)
                self._position_offset[chat_id] = position
                self._play_started_at[chat_id] = time.monotonic()
            raise

        song["video"] = target_video
        song["_stream_url"] = switched_song.get("_stream_url")
        song["_stream_headers"] = switched_song.get("_stream_headers") or {}
        song["file_path"] = media_path
        self._position_offset[chat_id] = position
        self._play_started_at[chat_id] = time.monotonic()
        if was_paused:
            self._paused_at[chat_id] = self._play_started_at[chat_id]
        else:
            self._paused_at.pop(chat_id, None)
        await self._update_player(chat_id)
        return "video" if target_video else "audio"

    async def attach_player_message(self, chat_id: int, message: Any) -> None:
        self.player_messages[chat_id] = message
        await self._update_player(chat_id)

    def _player_keyboard(self, chat_id: int) -> InlineKeyboardMarkup:
        live = self.live_streams.get(chat_id)
        if live:
            switch_label = "🔊 Switch to Audio" if live.get("mode") == "video" else "🎥 Switch to Video"
            return InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=switch_label, callback_data=f"music:stream_mode:{chat_id}")],
                [
                    InlineKeyboardButton(text="⏸ Pause", callback_data=f"music:pause:{chat_id}"),
                    InlineKeyboardButton(text="▶️ Resume", callback_data=f"music:resume:{chat_id}"),
                    InlineKeyboardButton(text="⏹ Stop", callback_data=f"music:stop:{chat_id}"),
                ],
            ])
        song = self.current_songs.get(chat_id)
        song_mode_is_video = bool(song and song.get("video"))
        controls = [
            [
                InlineKeyboardButton(text="▶️ Play", callback_data=f"music:play:{chat_id}"),
                InlineKeyboardButton(text="⏸ Pause", callback_data=f"music:pause:{chat_id}"),
                InlineKeyboardButton(text="▶️ Resume", callback_data=f"music:resume:{chat_id}"),
            ],
            [
                InlineKeyboardButton(text="⏭ Skip", callback_data=f"music:skip:{chat_id}"),
                InlineKeyboardButton(text="⏹ Stop", callback_data=f"music:stop:{chat_id}"),
            ],
        ]
        if not (song and song.get("local_path")):
            controls[1].append(InlineKeyboardButton(
                text="🔊 Audio" if song_mode_is_video else "🎬 Video",
                callback_data=f"music:video:{chat_id}",
            ))
        return InlineKeyboardMarkup(inline_keyboard=controls)

    @staticmethod
    def _duration_seconds(value: str) -> int:
        try:
            parts = [int(part) for part in str(value).split(":")]
            total = 0
            for part in parts:
                total = total * 60 + part
            return max(0, total)
        except (TypeError, ValueError):
            return 0

    def _player_text(self, chat_id: int) -> str:
        song = self.current_songs.get(chat_id)
        queue = self.queues.get(chat_id) or []
        radio = self.current_radio.get(chat_id)
        live = self.live_streams.get(chat_id)
        if live:
            mode_label = "🎥 VIDEO + AUDIO" if live.get("mode") == "video" else "🔊 AUDIO ONLY"
            playback_state = "⏸ PAUSED" if chat_id in self._paused_at else "▶️ PLAYING"
            return (
                "📡 <b>GARUDA LIVE STREAM</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"{playback_state} · 🔴 LIVE · {mode_label}\n"
                f"<b>{html.escape(str(live.get('title', 'Live Stream')))}</b>"
            )
        if radio:
            return (
                "📻 <b>GARUDA MUSIC PLAYER</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"🔴 <b>RADIO LIVE</b>\n{html.escape(radio['name'])}\n\n"
                f"📋 Queue: {len(queue)} songs"
            )
        if not song:
            return "🎵 <b>GARUDA MUSIC PLAYER</b>\n━━━━━━━━━━━━━━━━━━━━\n⏳ Queue empty — waiting for a new request."
        duration = self._duration_seconds(song.get("duration", ""))
        elapsed = self._position_offset.get(chat_id, 0.0)
        if chat_id in self._paused_at:
            elapsed += max(0.0, self._paused_at[chat_id] - self._play_started_at.get(chat_id, self._paused_at[chat_id]))
        elif chat_id in self._play_started_at:
            elapsed += max(0.0, time.monotonic() - self._play_started_at[chat_id])
        elapsed = min(elapsed, duration) if duration else elapsed
        progress = int((elapsed / duration) * 16) if duration else 0
        bar = "━" * min(16, progress) + "●" + "─" * max(0, 15 - progress)
        def stamp(seconds: float) -> str:
            value = max(0, int(seconds))
            return f"{value // 60:02d}:{value % 60:02d}"
        state = "⏸ PAUSED" if chat_id in self._paused_at else "▶️ PLAYING"
        mode = "🎬 VIDEO" if song.get("video") else "🎧 AUDIO"
        source_label = "📨 TELEGRAM AUDIO" if song.get("local_path") else "🌐 YOUTUBE"
        lines = [
            "🌈 <b>🦅 GARUDA • MUSIC STUDIO</b>",
            "╭━━━━━━━━━━━━━━━━━━━━╮",
            f"┃ {state}  •  {mode}",
            f"┃ {source_label}",
            "╰━━━━━━━━━━━━━━━━━━━━╯",
            f"🎶 <b>{html.escape(str(song.get('title', 'Unknown title')))}</b>",
            f"🎙️ Requested by: {html.escape(str(song.get('requester', 'Group member')))}",
            f"⏱ <code>{stamp(elapsed)} {bar} {stamp(duration) if duration else '--:--'}</code>",
            "",
            "💿 <b>COMING UP NEXT</b>",
        ]
        if len(queue) > 1:
            lines.extend(
                f"{index}. {html.escape(str(item.get('title', 'Unknown')))}"
                for index, item in enumerate(queue[1:6], 1)
            )
        else:
            lines.append("Queue empty")
        if len(queue) > 6:
            lines.append(f"…and {len(queue) - 6} more")
        return "\n".join(lines)

    async def _update_player(self, chat_id: int) -> None:
        message = self.player_messages.get(chat_id)
        if not message:
            return
        try:
            await message.edit_text(
                self._player_text(chat_id),
                reply_markup=self._player_keyboard(chat_id),
            )
        except Exception as exc:
            if "message is not modified" not in str(exc).lower():
                log.debug("Could not update music player message in %s: %s", chat_id, exc)

    def _start_player_refresh(self, chat_id: int) -> None:
        self._stop_player_refresh(chat_id)
        self._player_tasks[chat_id] = asyncio.create_task(self._player_refresh_loop(chat_id))

    def _stop_player_refresh(self, chat_id: int) -> None:
        task = self._player_tasks.pop(chat_id, None)
        if task and not task.done():
            task.cancel()

    async def _player_refresh_loop(self, chat_id: int) -> None:
        try:
            while chat_id in self.current_songs:
                await asyncio.sleep(15)
                await self._update_player(chat_id)
        except asyncio.CancelledError:
            raise
        finally:
            self._player_tasks.pop(chat_id, None)

    async def _delete_player(self, chat_id: int) -> None:
        message = self.player_messages.pop(chat_id, None)
        if message:
            try:
                await message.delete()
            except Exception as exc:
                log.debug("Could not delete music player message in %s: %s", chat_id, exc)

    def queue_text(self, chat_id: int) -> str:
        queue = self.queues.get(chat_id) or []
        if not queue:
            return "🎵 Queue ശൂന്യമാണ്."
        lines = ["🎶 <b>GARUDA Music Queue</b>"]
        for index, song in enumerate(queue[:20]):
            prefix = "▶️" if index == 0 and chat_id in self.playing else f"{index + 1}."
            lines.append(f"{prefix} {html.escape(str(song.get('title', 'Unknown')))} — {html.escape(str(song.get('duration', '?')))}")
        return "\n".join(lines)


music_service: MusicService | None = None
