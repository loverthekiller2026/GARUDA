"""Official-API social media feed integration for GARUDA."""
PLUGIN_KEY = "sm_feed"
from .handlers import router
from .service import SMFeedService
__all__ = ["PLUGIN_KEY", "router", "SMFeedService"]
