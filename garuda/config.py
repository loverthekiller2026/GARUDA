from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")
    bot_token: str = Field(min_length=20)
    bot_owner_id: int | None = None
    database_path: str = "/data/garuda.sqlite3"
    log_level: str = "INFO"

    @property
    def database_file(self) -> Path:
        return Path(self.database_path)

