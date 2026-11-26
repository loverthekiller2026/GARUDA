from garuda.plugins.music.radio import RADIO_STATIONS


def test_radio_catalog_contains_only_https_streams():
    assert RADIO_STATIONS
    assert len(RADIO_STATIONS) >= 8
    assert all(item["url"].startswith("https://") for item in RADIO_STATIONS.values())


def test_radio_catalog_has_unique_station_ids_and_names():
    assert len(RADIO_STATIONS) == len(set(RADIO_STATIONS))
    names = [item["name"] for item in RADIO_STATIONS.values()]
    assert len(names) == len(set(names))


def test_radio_catalog_contains_kerala_stations():
    assert "thrissur" in RADIO_STATIONS
    assert "kochi" in RADIO_STATIONS
    assert "manjeri" in RADIO_STATIONS


from garuda.plugins.music.service import MusicService


def test_music_video_id_accepts_youtube_ids_and_urls():
    video_id = "dQw4w9WgXcQ"
    assert MusicService.video_id(video_id) == video_id
    assert MusicService.video_id(f"https://www.youtube.com/watch?v={video_id}") == video_id
    assert MusicService.video_id(f"https://youtu.be/{video_id}?si=abc") == video_id
    assert MusicService.video_id(f"https://youtube.com/shorts/{video_id}") == video_id


def test_music_video_id_rejects_non_youtube_and_path_payloads():
    import pytest

    for value in (
        "https://example.com/video",
        "../../etc/passwd",
        "https://youtube.com/watch?v=../../",
        "https://youtu.be/not-a-valid-id",
    ):
        with pytest.raises(ValueError):
            MusicService.video_id(value)



def test_music_queue_rejects_more_than_twenty_tracks():
    import asyncio
    import pytest
    from types import SimpleNamespace

    async def run():
        settings = SimpleNamespace(
            music_download_dir="./data/music",
            shruthi_api_url="https://api01.shrutibots.site",
            shruthi_api_key="test-key",
        )
        service = MusicService(settings)
        service.queues[-1001] = [{"title": str(i)} for i in range(20)]
        with pytest.raises(ValueError):
            await service.enqueue(-1001, {"title": "21st"})

    asyncio.run(run())



def test_gplay_resolves_video_file_for_group_message_and_audio_stream():
    import asyncio
    from types import SimpleNamespace

    async def run():
        settings = SimpleNamespace(
            music_download_dir="./data/music",
            shruthi_api_url="https://api.shrutibots.in",
            shruthi_api_key="test-key",
        )
        service = MusicService(settings)
        requested_kinds = []

        async def fake_download(url, kind):
            requested_kinds.append(kind)
            return "/tmp/garuda-test-video.mp4"

        service._download = fake_download
        result = await service.resolve({
            "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "group_video": True,
            "video": False,
        })
        assert result == "/tmp/garuda-test-video.mp4"
        assert requested_kinds == ["video"]

    asyncio.run(run())



def test_gplay_builds_audio_only_voice_chat_stream():
    import garuda.plugins.music.service as music_service_module

    created = {}

    class FakeMediaStream:
        class Flags:
            IGNORE = "ignore"

        def __init__(self, path, **kwargs):
            created["path"] = path
            created.update(kwargs)

    original = music_service_module.MediaStream
    music_service_module.MediaStream = FakeMediaStream
    try:
        stream = MusicService._build_stream(
            "/tmp/example.mp4",
            {"video": False, "group_video": True},
        )
    finally:
        music_service_module.MediaStream = original

    assert isinstance(stream, FakeMediaStream)
    assert created["path"] == "/tmp/example.mp4"
    assert created["video_flags"] == "ignore"
    assert "video_parameters" not in created


def test_vplay_builds_video_voice_chat_stream():
    import garuda.plugins.music.service as music_service_module

    created = {}

    class FakeMediaStream:
        def __init__(self, path, **kwargs):
            created["path"] = path
            created.update(kwargs)

    original = music_service_module.MediaStream
    music_service_module.MediaStream = FakeMediaStream
    try:
        stream = MusicService._build_stream(
            "/tmp/example.mp4",
            {"video": True, "group_video": False},
        )
    finally:
        music_service_module.MediaStream = original

    assert isinstance(stream, FakeMediaStream)
    assert created["video_parameters"] is music_service_module.VideoQuality.HD_720p



def test_music_direct_fallback_uses_mp4_for_video_and_m4a_for_audio():
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace
    from unittest.mock import patch

    settings = SimpleNamespace(
        music_download_dir=tempfile.mkdtemp(),
        shruthi_api_url="https://api.shrutibots.in",
        shruthi_api_key=None,
    )
    service = MusicService(settings)

    class FakeYoutubeDL:
        def __init__(self, options):
            self.options = options

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def download(self, urls):
            extension = "mp4" if self.options.get("merge_output_format") == "mp4" else "m4a"
            Path(settings.music_download_dir, f"dQw4w9WgXcQ.{extension}").write_bytes(b"media")

    with patch("yt_dlp.YoutubeDL", FakeYoutubeDL):
        video = service._download_with_ytdlp(
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "video", "dQw4w9WgXcQ"
        )
        assert Path(video).suffix == ".mp4"

        audio = service._download_with_ytdlp(
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "audio", "dQw4w9WgXcQ"
        )
        assert Path(audio).suffix == ".m4a"


def test_music_ytdlp_uses_and_removes_temporary_cookie_file():
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace
    from unittest.mock import patch

    cookie_text = "# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t0\tTEST\tsecret-value"
    settings = SimpleNamespace(
        music_download_dir=tempfile.mkdtemp(),
        shruthi_api_url="https://api.shrutibots.in",
        shruthi_api_key=None,
        youtube_cookies=cookie_text,
    )
    service = MusicService(settings)
    captured = {}

    class FakeYoutubeDL:
        def __init__(self, options):
            self.options = options
            captured.update(options)

        def __enter__(self):
            cookie_path = Path(self.options["cookiefile"])
            captured["cookie_contents"] = cookie_path.read_text(encoding="utf-8")
            captured["cookie_mode"] = cookie_path.stat().st_mode & 0o777
            captured["cookie_path"] = str(cookie_path)
            return self

        def __exit__(self, *args):
            return False

        def download(self, urls):
            Path(settings.music_download_dir, "dQw4w9WgXcQ.m4a").write_bytes(b"media")

    with patch("yt_dlp.YoutubeDL", FakeYoutubeDL):
        result = service._download_with_ytdlp(
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "audio", "dQw4w9WgXcQ"
        )

    assert Path(result).suffix == ".m4a"
    assert cookie_text in captured["cookie_contents"]
    assert captured["cookie_mode"] == 0o600
    assert not Path(captured["cookie_path"]).exists()


def test_music_ytdlp_does_not_set_cookiefile_when_unconfigured():
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace
    from unittest.mock import patch

    settings = SimpleNamespace(
        music_download_dir=tempfile.mkdtemp(),
        shruthi_api_url="https://api.shrutibots.in",
        shruthi_api_key=None,
    )
    service = MusicService(settings)
    captured = {}

    class FakeYoutubeDL:
        def __init__(self, options):
            captured.update(options)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def download(self, urls):
            Path(settings.music_download_dir, "dQw4w9WgXcQ.m4a").write_bytes(b"media")

    with patch("yt_dlp.YoutubeDL", FakeYoutubeDL):
        service._download_with_ytdlp(
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "audio", "dQw4w9WgXcQ"
        )

    assert "cookiefile" not in captured


def test_music_shutdown_leaves_active_calls_without_global_stop_method():
    import asyncio
    from types import SimpleNamespace

    async def run():
        service = MusicService(SimpleNamespace(music_download_dir="./data/music"))
        calls = SimpleNamespace()
        left = []

        async def leave_call(chat_id):
            left.append(chat_id)

        calls.leave_call = leave_call
        service.calls = calls
        service.playing = {-1001, -1002}
        service.client = SimpleNamespace(stop=lambda: asyncio.sleep(0))

        await service.stop()

        assert set(left) == {-1001, -1002}
        assert not service.playing

    asyncio.run(run())


def test_ytdlp_format_selectors_allow_available_audio_and_video_formats():
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace
    from unittest.mock import patch

    settings = SimpleNamespace(
        music_download_dir=tempfile.mkdtemp(),
        shruthi_api_url="https://api.shrutibots.in",
        shruthi_api_key=None,
    )
    service = MusicService(settings)
    seen = []

    class FakeYoutubeDL:
        def __init__(self, options):
            seen.append(options.copy())

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def download(self, urls):
            extension = "mp4" if self_video else "webm"
            Path(settings.music_download_dir, f"dQw4w9WgXcQ.{extension}").write_bytes(b"media")

    self_video = False
    with patch("yt_dlp.YoutubeDL", FakeYoutubeDL):
        service._download_with_ytdlp(
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "audio", "dQw4w9WgXcQ"
        )
        self_video = True
        service._download_with_ytdlp(
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "video", "dQw4w9WgXcQ"
        )

    assert seen[0]["format"] == "bestaudio/best"
    assert seen[1]["format"] == "best[ext=mp4]/bestvideo*+bestaudio/best[ext=mp4]"
    assert seen[0]["js_runtimes"] == {"deno": {}}
    assert seen[1]["js_runtimes"] == {"deno": {}}


def test_gplay_upload_uses_bot_reply_and_silent_video():
    import asyncio
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace

    async def run():
        with tempfile.TemporaryDirectory() as directory:
            media = Path(directory, "clip.mp4")
            media.write_bytes(b"source-video")
            silent = Path(directory, "clip.silent.mp4")
            silent.write_bytes(b"muted-video")
            sent = {}

            async def send_video(**kwargs):
                sent.update(kwargs)

            async def make_silent(_path):
                return str(silent)

            bot = SimpleNamespace(send_video=send_video)
            service = MusicService(SimpleNamespace(music_download_dir=directory))
            service.bot = bot
            service._make_silent_group_video = make_silent
            await service._send_group_video(
                -1001, str(media),
                {"title": "Test", "reply_to_message_id": 123},
            )
            assert sent["chat_id"] == -1001
            assert sent["video"].path == str(silent)
            assert sent["supports_streaming"] is True
            assert sent["reply_to_message_id"] == 123
            assert sent["caption"] == "🎞️ Test"

    asyncio.run(run())


def test_gplay_silent_video_conversion_removes_audio_with_ffmpeg():
    import asyncio
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace
    from unittest.mock import patch

    async def run():
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory, "source.mp4")
            source.write_bytes(b"source")
            captured = {}

            class FakeProcess:
                returncode = 0

                async def communicate(self):
                    return b"", b""

            async def fake_exec(*args, **kwargs):
                captured["args"] = args
                Path(args[-1]).write_bytes(b"silent-video")
                return FakeProcess()

            service = MusicService(SimpleNamespace(music_download_dir=directory))
            with patch("asyncio.create_subprocess_exec", fake_exec):
                output = await service._make_silent_group_video(str(source))

            assert Path(output).name == "source.silent-480p.mp4"
            args = captured["args"]
            assert "-an" in args
            assert "0:v:0" in args
            assert "-c:v" in args and "libx264" in args
            assert Path(output).read_bytes() == b"silent-video"

    asyncio.run(run())


def test_gplay_conversion_uses_480p_then_360p_when_needed():
    import asyncio
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace
    from unittest.mock import patch

    async def run():
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory, "source.mp4")
            source.write_bytes(b"source")
            calls = []

            class FakeProcess:
                returncode = 0

                def __init__(self, output, oversized):
                    self.output = output
                    self.oversized = oversized

                async def communicate(self):
                    if self.oversized:
                        with open(self.output, "wb") as stream:
                            stream.seek(MusicService.MAX_GROUP_VIDEO_BYTES + 1)
                            stream.write(b"x")
                    else:
                        Path(self.output).write_bytes(b"small-video")
                    return b"", b""

            async def fake_exec(*args, **kwargs):
                output = args[-1]
                calls.append(args)
                return FakeProcess(output, len(calls) == 1)

            service = MusicService(SimpleNamespace(music_download_dir=directory))
            with patch("asyncio.create_subprocess_exec", fake_exec):
                result = await service._make_silent_group_video(str(source))

            assert result.endswith("source.silent.mp4")
            assert len(calls) == 2
            assert "scale=854:480:force_original_aspect_ratio=decrease:force_divisible_by=2" in calls[0]
            assert "scale=640:360:force_original_aspect_ratio=decrease:force_divisible_by=2" in calls[1]
            assert "-an" in calls[0] and "-an" in calls[1]
            assert Path(result).read_bytes() == b"small-video"

    asyncio.run(run())


def test_gplay_conversion_falls_back_to_360p_after_ffmpeg_error():
    import asyncio
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace
    from unittest.mock import patch

    async def run():
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory, "source.mp4")
            source.write_bytes(b"source")
            calls = []

            class FakeProcess:
                def __init__(self, output, succeeds):
                    self.output = output
                    self.succeeds = succeeds
                    self.returncode = 0 if succeeds else 1

                async def communicate(self):
                    if self.succeeds:
                        Path(self.output).write_bytes(b"360p-video")
                    return b"", b"" if self.succeeds else b"libx264 encoder error"

            async def fake_exec(*args, **kwargs):
                calls.append(args)
                return FakeProcess(args[-1], len(calls) == 2)

            service = MusicService(SimpleNamespace(music_download_dir=directory))
            with patch("asyncio.create_subprocess_exec", fake_exec):
                result = await service._make_silent_group_video(str(source))

            assert len(calls) == 2
            assert "scale=854:480:force_original_aspect_ratio=decrease:force_divisible_by=2" in calls[0]
            assert "scale=640:360:force_original_aspect_ratio=decrease:force_divisible_by=2" in calls[1]
            assert Path(result).read_bytes() == b"360p-video"

    asyncio.run(run())
