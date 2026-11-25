"""Privacy-light group activity analytics (counts only)."""

PLUGIN_KEY = "group_intelligence"

from .handlers import router

__all__ = ["PLUGIN_KEY", "router"]
