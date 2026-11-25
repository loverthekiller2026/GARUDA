"""Heuristic and optional AI-assisted phishing/scam detector."""

PLUGIN_KEY = "anti_fraud"

from .handlers import router
from .service import FraudDetector

__all__ = ["PLUGIN_KEY", "router", "FraudDetector"]
