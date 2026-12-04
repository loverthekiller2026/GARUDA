"""Join-request screening and privacy-first profile safety checks."""

PLUGIN_KEY = "join_safety"

from .handlers import router

__all__ = ["PLUGIN_KEY", "router"]
