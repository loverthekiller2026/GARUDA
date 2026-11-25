"""Per-group configurable spam and abusive-word filter."""

PLUGIN_KEY = "spam_words"

from .handlers import router

__all__ = ["PLUGIN_KEY", "router"]
