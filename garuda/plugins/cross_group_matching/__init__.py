"""Cross-Group Member Matching plugin."""

PLUGIN_KEY = "cross_group_matching"

from .handlers import router

__all__ = ["PLUGIN_KEY", "router"]
