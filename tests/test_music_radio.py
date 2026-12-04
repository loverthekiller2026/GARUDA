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
        service = MusicService(SimpleNamespace(music_download_dir="./data/music", shruthi_api_url="https://api.shrutibots.in", shruthi_api_key=None))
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

            assert Path(output).name == "source.silent.mp4"
            args = captured["args"]
            assert "-an" in args
            assert "0:v:0" in args
            assert "-c:v" in args and "libx264" in args
            assert Path(output).read_bytes() == b"silent-video"

    asyncio.run(run())


def test_music_queue_hands_off_from_radio_and_resumes_station():
    import asyncio
    from types import SimpleNamespace

    async def run():
        service = MusicService(SimpleNamespace(
            music_download_dir="./data/music",
            shruthi_api_url="https://api.shrutibots.in",
            shruthi_api_key=None,
        ))
        chat_id = -100123
        station = {"url": "https://radio.example/live.m3u8", "name": "Test Radio"}
        service.current_radio[chat_id] = station
        service.playing.add(chat_id)

        async def fake_play_next(target_chat):
            service.playing.add(target_chat)
            service.current_songs[target_chat] = service.queues[target_chat][0]

        service.play_next = fake_play_next
        await service.enqueue(chat_id, {
            "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "title": "Requested song",
            "duration": "3:00",
        })
        assert service.radio_return[chat_id] == station
        assert chat_id not in service.current_radio
        assert service.current_songs[chat_id]["title"] == "Requested song"

        played = []

        class FakeMediaStream:
            class Flags:
                IGNORE = "ignore"

            def __init__(self, url, **kwargs):
                self.url = url
                self.kwargs = kwargs

        async def play(target_chat, stream):
            played.append((target_chat, stream.url))

        import garuda.plugins.music.service as module
        original = module.MediaStream
        module.MediaStream = FakeMediaStream
        try:
            service.calls = SimpleNamespace(play=play)
            await service._resume_radio(chat_id)
        finally:
            module.MediaStream = original

        assert played == [(chat_id, station["url"])]
        assert service.current_radio[chat_id] == station
        assert chat_id not in service.radio_return

    asyncio.run(run())


def test_empty_queue_exit_leaves_voice_chat_after_configured_timeout():
    import asyncio
    from types import SimpleNamespace

    async def run():
        service = MusicService(SimpleNamespace(
            music_download_dir="./data/music",
            shruthi_api_url="https://api.shrutibots.in",
            shruthi_api_key=None,
            music_empty_queue_timeout=0,
        ))
        left = []

        async def leave_call(chat_id):
            left.append(chat_id)

        service.calls = SimpleNamespace(leave_call=leave_call)
        service._schedule_empty_queue_exit(-100123)
        await asyncio.sleep(0.05)
        assert left == [-100123]

    asyncio.run(run())


def test_player_message_is_edited_with_controls_and_queue():
    import asyncio
    from types import SimpleNamespace

    async def run():
        service = MusicService(SimpleNamespace(music_download_dir="./data/music", shruthi_api_url="https://api.shrutibots.in", shruthi_api_key=None))
        message = SimpleNamespace()
        message.edits = []

        async def edit_text(text, reply_markup=None):
            message.edits.append((text, reply_markup))

        message.edit_text = edit_text
        service.player_messages[-100123] = message
        service.current_songs[-100123] = {
            "title": "Current song",
            "duration": "3:30",
            "requester": "GARUDA user",
        }
        service.queues[-100123] = [
            service.current_songs[-100123],
            {"title": "Next song", "duration": "2:00"},
        ]
        service._play_started_at[-100123] = 1.0
        await service._update_player(-100123)

        assert len(message.edits) == 1
        text, keyboard = message.edits[0]
        assert "Current song" in text
        assert "Next song" in text
        assert "GARUDA user" in text
        callbacks = [
            button.callback_data
            for row in keyboard.inline_keyboard
            for button in row
        ]
        assert callbacks == [
            "music:play:-100123",
            "music:pause:-100123",
            "music:resume:-100123",
            "music:skip:-100123",
            "music:stop:-100123",
            "music:video:-100123",
        ]

    asyncio.run(run())


def test_player_video_button_toggles_audio_to_video_and_back():
    import asyncio
    from types import SimpleNamespace

    async def run():
        service = MusicService(SimpleNamespace(music_download_dir="./data/music", shruthi_api_url="https://api.shrutibots.in", shruthi_api_key=None))
        song = {"title": "Current song", "url": "https://youtube.com/watch?v=dQw4w9WgXcQ", "video": False}
        service.current_songs[-100123] = song
        played = []
        service.calls = SimpleNamespace(
            play=lambda chat_id, stream: asyncio.sleep(0, result=played.append((chat_id, stream))),
            pause=lambda chat_id: asyncio.sleep(0),
            resume=lambda chat_id: asyncio.sleep(0),
        )
        service.resolve = lambda item: asyncio.sleep(0, result="/tmp/" + ("video" if item["video"] else "audio") + ".mp4")
        service._build_stream = lambda path, item: ("video" if item["video"] else "audio", path)
        first_mode = await service.toggle_current_media_mode(-100123)
        assert first_mode == "video"
        assert song["video"] is True
        assert song["file_path"] == "/tmp/video.mp4"

        second_mode = await service.toggle_current_media_mode(-100123)
        assert second_mode == "audio"
        assert song["video"] is False
        assert song["file_path"] == "/tmp/audio.mp4"
        assert [stream for _, stream in played] == [
            ("video", "/tmp/video.mp4"),
            ("audio", "/tmp/audio.mp4"),
        ]

    asyncio.run(run())


def test_radio_catalog_includes_vc_radio_presets():
    from garuda.plugins.music.radio import RADIO_STATIONS

    assert RADIO_STATIONS["club_fm"]["name"] == "94.3 Club FM"
    assert RADIO_STATIONS["nammude_radio"]["name"] == "Nammude Radio"
    assert RADIO_STATIONS["ente_radio"]["url"].startswith("https://")
    assert RADIO_STATIONS["akasavani_101_9"]["url"].startswith("https://")


def test_custom_radio_station_add_and_lookup_persistently(tmp_path, monkeypatch):
    import asyncio
    import aiosqlite
    from types import SimpleNamespace
    from garuda.plugins.music.handlers import _custom_radio_stations, _find_radio_station
    from garuda.database import Database

    async def run():
        database_path = str(tmp_path / "garuda.sqlite3")
        await Database(database_path).initialize()
        service = MusicService(SimpleNamespace(
            music_download_dir=str(tmp_path / "music"),
            shruthi_api_url="https://api.shrutibots.in",
            shruthi_api_key=None,
            database_path=database_path,
        ))
        import garuda.plugins.music.handlers as handlers
        monkeypatch.setattr(handlers, "_service", lambda: service)
        async with aiosqlite.connect(database_path) as db:
            await db.execute(
                "INSERT INTO music_radio_stations(name, url, added_by) VALUES (?, ?, ?)",
                ("Test Kerala FM", "https://radio.example/live.mp3", 123),
            )
            await db.commit()
        stations = await _custom_radio_stations()
        assert len(stations) == 1
        assert stations[0]["name"] == "Test Kerala FM"
        assert (await _find_radio_station(stations[0]["id"]))["url"] == "https://radio.example/live.mp3"
        assert (await _find_radio_station("test kerala fm"))["name"] == "Test Kerala FM"

    asyncio.run(run())


def test_custom_radio_station_lookup_accepts_valid_stream_url():
    import asyncio
    from types import SimpleNamespace
    import garuda.plugins.music.handlers as handlers

    async def run():
        service = MusicService(SimpleNamespace(
            music_download_dir="./data/music",
            shruthi_api_url="https://api.shrutibots.in",
            shruthi_api_key=None,
            database_path=":memory:",
        ))
        original = handlers._service
        handlers._service = lambda: service
        try:
            station = await handlers._find_radio_station("https://example.org/live.mp3")
        finally:
            handlers._service = original
        assert station == {"name": "Custom stream", "url": "https://example.org/live.mp3"}

    asyncio.run(run())



def test_live_stream_builder_switches_between_video_and_audio_modes():
    import garuda.plugins.music.service as music_service_module

    created = []

    class FakeMediaStream:
        class Flags:
            IGNORE = "ignore"

        def __init__(self, url, **kwargs):
            created.append((url, kwargs))

    original = music_service_module.MediaStream
    music_service_module.MediaStream = FakeMediaStream
    try:
        MusicService._build_live_stream("https://example.com/live.m3u8", "video")
        MusicService._build_live_stream("https://example.com/live.m3u8", "audio")
    finally:
        music_service_module.MediaStream = original

    assert created[0][0] == "https://example.com/live.m3u8"
    assert created[0][1]["video_parameters"] is music_service_module.VideoQuality.HD_720p
    assert created[1][1]["video_flags"] == "ignore"
    assert created[1][1]["audio_parameters"] is music_service_module.AudioQuality.HIGH


def test_live_stream_resolver_accepts_direct_video_and_audio_urls():
    import asyncio
    from types import SimpleNamespace

    async def run():
        settings = SimpleNamespace(
            music_download_dir="./data/music",
            shruthi_api_url="https://api.shrutibots.in",
            shruthi_api_key=None,
        )
        service = MusicService(settings)
        video = await service.resolve_live_stream("https://cdn.example.com/live.m3u8")
        audio = await service.resolve_live_stream("https://cdn.example.com/live.mp3")
        assert video["has_video"] is True
        assert audio["has_video"] is False
        assert video["url"].endswith("live.m3u8")
        assert audio["url"].endswith("live.mp3")

    asyncio.run(run())



def test_live_stream_resolver_passes_railway_youtube_cookies_and_cleans_temp_file(tmp_path, monkeypatch):
    import os
    import sys
    import types
    from types import SimpleNamespace

    captured = {}

    class FakeYoutubeDL:
        def __init__(self, options):
            captured["options"] = options

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=False):
            cookie_path = captured["options"]["cookiefile"]
            assert os.path.isfile(cookie_path)
            captured["cookie_content"] = open(cookie_path, encoding="utf-8").read()
            assert url == "https://www.youtube.com/live/abcdefghijk"
            assert download is False
            return {
                "url": "https://cdn.example.com/live.m3u8",
                "title": "Test Live",
                "vcodec": "avc1",
                "acodec": "aac",
            }

    monkeypatch.setitem(sys.modules, "yt_dlp", types.SimpleNamespace(YoutubeDL=FakeYoutubeDL))
    settings = SimpleNamespace(
        music_download_dir=str(tmp_path / "music"),
        youtube_cookies="# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t0\tCONSENT\tYES+1",
    )
    service = MusicService(settings)

    result = service._extract_live_stream_sync("https://www.youtube.com/live/abcdefghijk")

    assert result == {
        "url": "https://cdn.example.com/live.m3u8",
        "title": "Test Live",
        "has_video": True,
    }
    assert captured["cookie_content"].startswith("# Netscape HTTP Cookie File")
    assert not os.path.exists(captured["options"]["cookiefile"])
