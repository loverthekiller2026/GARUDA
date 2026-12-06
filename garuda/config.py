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
    log_group_id: int | None = None
    support_group_url: str | None = None
    support_group_id: int | None = None
    support_channel_url: str | None = None
    railway_api_token: str | None = None
    railway_service_id: str | None = None
    railway_environment_id: str | None = None
    railway_trial_end_date: str | None = None
    start_image_url: str | None = None
    ping_image_url: str | None = None
    help_image_url: str | None = None
    # Music plugin: Pyrogram StringSession authentication only.
    pyrogram_api_id: int | None = None
    pyrogram_api_hash: str | None = None
    pyrogram_session_string: str | None = None
    shruthi_api_url: str = "https://api.shrutibots.in"
    shruthi_api_key: str | None = None
    youtube_cookies: str | None = None
    music_download_dir: str = "./data/music"
    music_empty_queue_timeout: int = 60
    smfeed_youtube_api_key: str | None = None
    smfeed_instagram_access_token: str | None = None
    smfeed_facebook_page_access_token: str | None = None
    meta_graph_api_version: str = "v27.0"
    chatbot_api_url: str | None = None
    chatbot_api_key: str | None = None
    chatbot_model: str | None = None
    # Optional vision-capable OpenAI-compatible endpoint for Join Safety image checks.
    profile_safety_api_url: str | None = None
    profile_safety_api_key: str | None = None
    profile_safety_model: str | None = None

    @property
    def database_file(self) -> Path:
        return Path(self.database_path)

    @property
    def music_user_client_configured(self) -> bool:
        return bool(self.pyrogram_api_id and self.pyrogram_api_hash and self.pyrogram_session_string)
