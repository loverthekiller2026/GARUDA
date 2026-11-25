"""Voice-chat membership monitoring and moderation."""

PLUGIN_KEY = "vc_management"

from .handlers import router
from .service import VCGuardService

__all__ = ["PLUGIN_KEY", "router", "VCGuardService"]
