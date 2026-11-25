"""Custom group welcome and goodbye messages."""

PLUGIN_KEY = "welcome_goodbye"

from .handlers import router

__all__ = ["PLUGIN_KEY", "router"]
