"""Track recent group activity and warn after seven inactive days."""

PLUGIN_KEY = "inactive_members"

from .handlers import router
from .service import InactiveMemberService

__all__ = ["PLUGIN_KEY", "router", "InactiveMemberService"]
