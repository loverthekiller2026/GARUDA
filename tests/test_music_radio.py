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
