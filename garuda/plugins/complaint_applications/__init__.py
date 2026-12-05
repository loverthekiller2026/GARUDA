"""Private complaint and application submission with support-group review."""

PLUGIN_KEY = "complaint_applications"

from .handlers import router

__all__ = ["PLUGIN_KEY", "router"]
