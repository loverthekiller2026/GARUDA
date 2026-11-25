from aiogram import Dispatcher
from . import PLUGIN_CATALOG


def register_plugins(dispatcher: Dispatcher) -> None:
    # Feature routers are attached as implementations are completed.
    # This keeps the catalog and the implemented-feature status distinct.
    dispatcher["plugin_catalog"] = PLUGIN_CATALOG
