"""Private user support tickets with a group-admin inbox."""

PLUGIN_KEY = "help_desk"

from .handlers import router

__all__ = ["PLUGIN_KEY", "router"]
