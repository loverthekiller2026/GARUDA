from dataclasses import dataclass
from aiogram import Router

@dataclass(frozen=True)
class PluginInfo:
    key: str
    title: str
    description: str

class Plugin:
    info: PluginInfo
    router: Router

    def __init__(self, info: PluginInfo):
        self.info = info
        self.router = Router(name=info.key)

