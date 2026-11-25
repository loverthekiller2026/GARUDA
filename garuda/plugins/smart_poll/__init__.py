"""Telegram native polls and elections."""

PLUGIN_KEY = "smart_poll"

from .handlers import router

__all__ = ["PLUGIN_KEY", "router"]
