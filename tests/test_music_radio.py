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
