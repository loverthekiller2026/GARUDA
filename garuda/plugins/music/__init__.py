"""Music plugin: YouTube search, Shruthi API downloads and PyTgCalls playback."""

PLUGIN_KEY = "music"

from .handlers import router
from .service import MusicService

__all__ = ["PLUGIN_KEY", "router", "MusicService"]
