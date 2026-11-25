"""RSS-based Kerala/Malayalam news feeds for groups."""

PLUGIN_KEY = "news_feeds"

from .handlers import router
from .service import NewsFeedService

__all__ = ["PLUGIN_KEY", "router", "NewsFeedService"]
