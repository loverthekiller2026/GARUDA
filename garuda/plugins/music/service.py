from __future__ import annotations

import asyncio
import html
import logging
import os
import random
import re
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
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import FSInputFile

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
        self.api_url = settings.shruthi_api_url.rstrip("/")
        self.api_key = settings.shruthi_api_key
        self._cache: dict[str, str] = {}
        self._prefetch_tasks: dict[str, asyncio.Task] = {}
        self._ignore_stream_end_until: dict[int, float] = {}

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
        tasks = list(self._prefetch_tasks.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._prefetch_tasks.clear()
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

    async def search(self, query: str) -> dict:
        result = await VideosSearch(query, limit=1).next()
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
        }
        if kind == "video":
            # /gplay and /vplay need a Telegram-compatible MP4 container.
            options.update({
                "format": "best[ext=mp4]/bestvideo*+bestaudio/best[ext=mp4]",
                "js_runtimes": {"deno": {}},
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
            # Try the configured Shruthi host and its published alternatives first.
            api_hosts = [
                self.api_url,
                "https://api.shrutibots.in",
                "https://shrutibots.site",
                "https://api01.shrutibots.site",
            ]
            hosts = list(dict.fromkeys(host.rstrip("/") for host in api_hosts if host))
            temp_path = final_path.with_name(
                f"{final_path.name}.{os.getpid()}.{id(asyncio.current_task())}.part"
            )
            timeout = aiohttp.ClientTimeout(total=900, connect=20, sock_read=90)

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

                if index < len(hosts) - 1:
                    await asyncio.sleep(min(1.5 * (index + 1), 4.0))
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
        # /vplay needs an MP4 for the VC video stream; /gplay needs the same
        # MP4 for the group message while sending audio-only to the VC.
        media_kind = "video" if song.get("video") or song.get("group_video") else "audio"
        return await self._download(song["url"], media_kind)

    async def enqueue(self, chat_id: int, song: dict) -> int:
        queue = self.queues.setdefault(chat_id, [])
        if len(queue) >= 20:
            raise ValueError("Music queue full ആണ്. പരമാവധി 20 tracks മാത്രം.")
        queue.append(song)
        if chat_id not in self.playing:
            await self.play_next(chat_id)
        # Warm the next queued item while the current song is playing.
        if len(queue) > 1:
            upcoming = queue[1]
            kind = "video" if upcoming.get("video") or upcoming.get("group_video") else "audio"
            key = f"{kind}:{self.video_id(upcoming['url'])}"
            task = self._prefetch_tasks.get(key)
            if task is None or task.done():
                async def _warm() -> None:
                    try:
                        await self.resolve(upcoming)
                    except Exception as exc:
                        log.warning("Music prefetch failed for %s: %s", key, exc)
                    finally:
                        self._prefetch_tasks.pop(key, None)
                self._prefetch_tasks[key] = asyncio.create_task(_warm())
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
    def _build_stream(media_path: str, song: dict) -> MediaStream:
        """Build the VC stream: only /vplay includes video; /gplay is audio-only."""
        if song.get("video"):
            return MediaStream(
                media_path,
                audio_parameters=AudioQuality.HIGH,
                video_parameters=VideoQuality.HD_720p,
            )
        return MediaStream(
            media_path,
            audio_parameters=AudioQuality.HIGH,
            video_flags=MediaStream.Flags.IGNORE,
        )

    MAX_GROUP_VIDEO_BYTES = 49 * 1024 * 1024

    async def _make_silent_group_video(self, media_path: str) -> str:
        """Create a muted MP4 at 480p, falling back to 360p and a compatible encoder."""
        source = Path(media_path)
        failures: list[str] = []

        # Reuse only a complete output for one of the requested resolutions.
        for height in (480, 360):
            cached = source.with_name(f"{source.stem}.silent-{height}p.mp4")
            if cached.is_file() and 0 < cached.stat().st_size <= self.MAX_GROUP_VIDEO_BYTES:
                return str(cached)

        for height, width in ((480, 854), (360, 640)):
            output = source.with_name(f"{source.stem}.silent-{height}p.mp4")
            output.unlink(missing_ok=True)
            # Some FFmpeg builds or source streams fail in libx264. Try the
            # broadly available MPEG-4 Part 2 encoder before dropping resolution.
            encoders = (
                ("libx264", ["-preset", "veryfast", "-crf", "28"]),
                ("mpeg4", ["-q:v", "5"]),
            )
            encoded = False
            for encoder, encoder_args in encoders:
                process = await asyncio.create_subprocess_exec(
                    "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                    "-filter_threads", "1", "-i", str(source),
                    "-map", "0:v:0", "-an",
                    "-vf",
                    f"scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2",
                    "-c:v", encoder, *encoder_args,
                    "-pix_fmt", "yuv420p", "-threads:v", "1",
                    "-movflags", "+faststart", str(output),
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.PIPE,
                )
                try:
                    _, stderr = await asyncio.wait_for(process.communicate(), timeout=900)
                except asyncio.TimeoutError:
                    process.kill()
                    await process.communicate()
                    output.unlink(missing_ok=True)
                    failures.append(f"{height}p {encoder} conversion timed out")
                    continue

                if process.returncode == 0 and output.is_file() and output.stat().st_size:
                    encoded = True
                    break

                output.unlink(missing_ok=True)
                detail = (stderr or b"").decode("utf-8", "replace")[-900:]
                failures.append(
                    f"{height}p {encoder} failed: {detail or 'no FFmpeg diagnostics'}"
                )
                log.warning("%s; trying fallback encoder/resolution", failures[-1])

            if not encoded:
                continue

            size = output.stat().st_size
            if size <= self.MAX_GROUP_VIDEO_BYTES:
                log.info(
                    "Created silent %sp group video: %s (%.1f MiB)",
                    height, output, size / (1024 * 1024),
                )
                return str(output)

            failures.append(
                f"{height}p output exceeded 49 MiB ({size / (1024 * 1024):.1f} MiB)"
            )
            log.warning("%s; trying lower resolution", failures[-1])
            output.unlink(missing_ok=True)

        raise RuntimeError(
            "Muted video conversion failed at 480p and 360p. "
            + " | ".join(failures[-4:])
        )

    async def _send_group_video(self, chat_id: int, media_path: str, song: dict) -> None:
        """Send the compressed, audio-free MP4 to the group as a native video."""
        if not self.bot:
            raise RuntimeError("Telegram bot client is not available for group video upload.")

        silent_path = await self._make_silent_group_video(media_path)
        size = Path(silent_path).stat().st_size
        if size <= 0 or size > self.MAX_GROUP_VIDEO_BYTES:
            raise RuntimeError("Compressed group video is outside the Telegram Bot API upload limit.")

        send_kwargs = {
            "chat_id": chat_id,
            "video": FSInputFile(silent_path),
            "caption": f"🎞️ {html.escape(str(song.get('title') or 'GARUDA'))}",
            "supports_streaming": True,
        }
        reply_to_message_id = song.get("reply_to_message_id")
        if reply_to_message_id is not None:
            try:
                await self.bot.send_video(
                    **send_kwargs,
                    reply_to_message_id=reply_to_message_id,
                )
            except TelegramBadRequest as exc:
                # The command may have been deleted while the song was downloading
                # or waiting in the queue. A missing reply target must not block
                # playback; retry the same upload as a normal group message.
                if "message to be replied not found" not in str(exc).lower():
                    raise
                log.warning(
                    "Original /gplay command %s is no longer available in %s; "
                    "sending the video without a reply",
                    reply_to_message_id,
                    chat_id,
                )
                await self.bot.send_video(**send_kwargs)
        else:
            await self.bot.send_video(**send_kwargs)
        log.info("Sent silent group video for %s (%s)", song.get("title"), silent_path)

    async def play_next(self, chat_id: int) -> None:
        lock = self.locks.setdefault(chat_id, asyncio.Lock())
        async with lock:
            if chat_id in self.playing:
                return
            queue = self.queues.get(chat_id) or []
            if not queue:
                self.queues.pop(chat_id, None)
                return
            if not self.calls:
                raise RuntimeError("Music assistant is not configured. Set Pyrogram StringSession and Shruthi API key.")
            song = queue[0]
            generation = self.generations.get(chat_id, 0)
            self.playing.add(chat_id)
            try:
                media_path = await self.resolve(song)
                if self.generations.get(chat_id, 0) != generation or not queue or queue[0] is not song:
                    self.playing.discard(chat_id)
                    return
                if song.get("group_video") and not song.get("_group_video_sent"):
                    await self._send_group_video(chat_id, media_path, song)
                    song["_group_video_sent"] = True

                stream = self._build_stream(media_path, song)
                try:
                    await self.calls.play(chat_id, stream)
                except NoActiveGroupCall:
                    await self._ensure_voice_chat(chat_id)
                    await self.calls.play(chat_id, stream)
                song["file_path"] = media_path
                song["status"] = "playing"
                log.info("Now playing in %s: %s", chat_id, song.get("title"))
            except Exception:
                if queue and queue[0] is song:
                    queue.pop(0)
                self.playing.discard(chat_id)
                # Do not strand later tracks when one download/stream fails.
                if self.queues.get(chat_id):
                    asyncio.create_task(self._retry_queue(chat_id))
                raise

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
        try:
            await self.play_next(chat_id)
        except Exception:
            log.exception("Unable to start next queued track in %s", chat_id)


    async def play_radio(self, chat_id: int, stream_url: str, station_name: str) -> None:
        """Replace current playback with a live radio HLS stream."""
        if not self.calls:
            raise RuntimeError("Music assistant is not running.")
        self.generations[chat_id] = self.generations.get(chat_id, 0) + 1
        self.queues.pop(chat_id, None)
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
            log.info("Radio started in %s: %s", chat_id, station_name)
        except Exception:
            self.playing.discard(chat_id)
            raise

    async def pause(self, chat_id: int) -> None:
        if not self.calls:
            raise RuntimeError("Music assistant is not running.")
        await self.calls.pause(chat_id)

    async def resume(self, chat_id: int) -> None:
        if not self.calls:
            raise RuntimeError("Music assistant is not running.")
        await self.calls.resume(chat_id)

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
            try:
                await self.calls.leave_call(chat_id)
            except NoActiveGroupCall:
                pass
            self.queues.pop(chat_id, None)

    async def stop_chat(self, chat_id: int) -> None:
        self.generations[chat_id] = self.generations.get(chat_id, 0) + 1
        if self.calls:
            try:
                await self.calls.leave_call(chat_id)
            except NoActiveGroupCall:
                pass
        self.queues.pop(chat_id, None)
        self.playing.discard(chat_id)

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
