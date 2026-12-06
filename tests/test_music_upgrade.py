import asyncio
from types import SimpleNamespace

from garuda.plugins.music.service import MusicService


def _service(tmp_path):
    return MusicService(SimpleNamespace(
        music_download_dir=str(tmp_path),
        shruthi_api_url="https://api.shrutibots.in",
        shruthi_api_key=None,
    ))


def test_youtube_watch_url_is_accepted_without_search(monkeypatch, tmp_path):
    service = _service(tmp_path)
    calls = []

    def metadata(url, video_id):
        calls.append((url, video_id))
        return {"url": url, "title": "Direct URL track", "duration": "3:21",
                "thumbnail": "", "video": False, "source": "youtube"}

    monkeypatch.setattr(service, "_extract_video_info_sync", metadata)
    result = asyncio.run(service.search("https://youtu.be/dQw4w9WgXcQ"))
    assert result["title"] == "Direct URL track"
    assert calls == [("https://youtu.be/dQw4w9WgXcQ", "dQw4w9WgXcQ")]


def test_resolve_returns_local_telegram_audio_without_downloading(tmp_path):
    audio = tmp_path / "telegram-track.mp3"
    audio.write_bytes(b"audio")
    service = _service(tmp_path)
    result = asyncio.run(service.resolve({"local_path": str(audio), "title": "Telegram audio"}))
    assert result == str(audio)


def test_build_stream_seeks_to_saved_position(monkeypatch):
    import garuda.plugins.music.service as service_module
    captured = []

    class FakeMediaStream:
        class Flags:
            IGNORE = "ignore"

        def __init__(self, path, **kwargs):
            captured.append((path, kwargs))

    monkeypatch.setattr(service_module, "MediaStream", FakeMediaStream)
    MusicService._build_stream("/tmp/song.mp4", {"video": True, "_seek_seconds": 83.5})
    assert captured[0][0] == "/tmp/song.mp4"
    assert captured[0][1]["ffmpeg_parameters"] == "-ss 83.500"
    assert "video_parameters" in captured[0][1]


def test_current_position_includes_elapsed_playback_and_saved_offset(tmp_path, monkeypatch):
    import garuda.plugins.music.service as service_module
    service = _service(tmp_path)
    chat_id = -100123
    service.current_songs[chat_id] = {"duration": "5:00"}
    service._position_offset[chat_id] = 12.0
    service._play_started_at[chat_id] = 100.0
    monkeypatch.setattr(service_module.time, "monotonic", lambda: 145.0)
    assert service._current_position(chat_id) == 57.0


def test_music_player_uses_colourful_studio_panel(tmp_path):
    service = _service(tmp_path)
    chat_id = -100123
    service.current_songs[chat_id] = {
        "title": "Test track", "duration": "3:00", "requester": "Tester",
        "url": "https://youtu.be/dQw4w9WgXcQ",
    }
    service.queues[chat_id] = [service.current_songs[chat_id]]
    panel = service._player_text(chat_id)
    assert "🌈" in panel
    assert "GARUDA" in panel
    assert "Test track" in panel
