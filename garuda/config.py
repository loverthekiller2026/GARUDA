from pathlib import Path
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True)
    bot_token: str = Field(min_length=20)
    bot_owner_id: int | None = None
    # DATABASE_PATH is canonical; DATABASE is accepted as a backwards-compatible alias.
    database_path: str = Field(
        default="./data/garuda.sqlite3",
        validation_alias=AliasChoices("DATABASE_PATH", "DATABASE"),
    )
    log_level: str = "INFO"
    # Optional Telegram group for centralized application logs (INFO and above).
    log_group_id: int | None = None
    # Optional support links shown as URL buttons in /start and /help.
    support_group_url: str | None = None
    support_channel_url: str | None = None
    # Optional Railway API credentials for owner-only service controls.
    railway_api_token: str | None = None
    railway_service_id: str | None = None
    railway_environment_id: str | None = None
    # Optional direct image URLs for the bot's public command UI.
    start_image_url: str | None = None
    ping_image_url: str | None = None
    help_image_url: str | None = None
    # Music plugin: Pyrogram StringSession authentication only.
    pyrogram_api_id: int | None = None
    pyrogram_api_hash: str | None = None
    pyrogram_session_string: str | None = None
    # Same Shruthi API endpoint and query contract used by ShizuMusic.
    shruthi_api_url: str = "https://api.shrutibots.in"
    shruthi_api_key: str | None = None
    # Optional Netscape-format YouTube cookies; keep only in Railway Variables.
    youtube_cookies: str | None = None
    music_download_dir: str = "./data/music"
    # Leave the voice chat after this many seconds with no queued songs.
    music_empty_queue_timeout: int = 60
    # Official API credentials for SM Feed; secrets are supplied via Railway Variables.
    smfeed_youtube_api_key: str | None = None
    smfeed_instagram_access_token: str | None = None
    smfeed_facebook_page_access_token: str | None = None
    meta_graph_api_version: str = "v27.0"
    # Optional OpenAI-compatible multilingual chatbot provider.
    chatbot_api_url: str | None = None
    chatbot_api_key: str | None = None
    chatbot_model: str | None = None

    @property
    def database_file(self) -> Path:
        return Path(self.database_path)

    @property
    def music_user_client_configured(self) -> bool:
        return bool(self.pyrogram_api_id and self.pyrogram_api_hash and self.pyrogram_session_string)
