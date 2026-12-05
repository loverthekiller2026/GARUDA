"""Per-group anti-flood, anti-raid lockdown and new-member CAPTCHA."""

PLUGIN_KEY = "group_security"

from .handlers import router

__all__ = ["PLUGIN_KEY", "router"]
