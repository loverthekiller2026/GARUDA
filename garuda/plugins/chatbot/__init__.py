"""Optional multilingual AI chat companion."""

PLUGIN_KEY = "chatbot"

from .handlers import router
from .service import ChatbotService

__all__ = ["PLUGIN_KEY", "router", "ChatbotService"]
