"""Kerala Malayalam radio streams (Akashvani/Prasar Bharati relay URLs).

The station directory is limited to Kerala-origin stations. Stream endpoints
are public HLS URLs mirrored from the Akashvani station directory.
"""
from __future__ import annotations

RADIO_STATIONS: dict[str, dict[str, str]] = {
    "devikulam": {
        "name": "Akashvani Devikulam",
        "url": "https://radio.wavespb.com/live/e97acc829da9bf2a/e97acc829da9bf2a.m3u8",
    },
    "kannur": {
        "name": "Akashvani Kannur",
        "url": "https://radio.wavespb.com/live/b82c91a395fc4a7d/b82c91a395fc4a7d.m3u8",
    },
    "rainbow_kochi": {
        "name": "FM Rainbow Kochi",
        "url": "https://radio.wavespb.com/live/7df6f2a8c3c4d33b/7df6f2a8c3c4d33b.m3u8",
    },
    "kochi": {
        "name": "Akashvani Kochi",
        "url": "https://radio.wavespb.com/live/70400e7510e87cdf/70400e7510e87cdf.m3u8",
    },
    "calicut": {
        "name": "Akashvani Calicut",
        "url": "https://radio.wavespb.com/live/8321393de70015fc/8321393de70015fc.m3u8",
    },
    "real_fm": {
        "name": "Akashvani Kozhikode Real FM",
        "url": "https://radio.wavespb.com/live/b69c296065db7627/b69c296065db7627.m3u8",
    },
    "manjeri": {
        "name": "Akashvani Manjeri",
        "url": "https://radio.wavespb.com/live/58390a2ed33cea4a/58390a2ed33cea4a.m3u8",
    },
    "thrissur": {
        "name": "Akashvani Thrissur",
        "url": "https://radio.wavespb.com/live/f70fdeca437dc326/f70fdeca437dc326.m3u8",
    },
    "kerala": {
        "name": "Akashvani Kerala",
        "url": "https://radio.wavespb.com/live/6ff13de7ea9b53d7/6ff13de7ea9b53d7.m3u8",
    },
    "vb_malayalam": {
        "name": "Vividh Bharati Malayalam",
        "url": "https://radio.wavespb.com/live/ad3a8436a329e2d6/ad3a8436a329e2d6.m3u8",
    },
}
