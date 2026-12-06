from garuda.config import Settings


def test_database_path_defaults_when_no_database_variable(monkeypatch):
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.delenv("DATABASE", raising=False)
    settings = Settings(_env_file=None, bot_token="x" * 30)
    assert settings.database_path == "./data/garuda.sqlite3"


def test_database_variable_is_accepted_as_alias(monkeypatch):
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.setenv("DATABASE", "/tmp/garuda-from-database.sqlite3")
    settings = Settings(_env_file=None, bot_token="x" * 30)
    assert settings.database_path == "/tmp/garuda-from-database.sqlite3"


def test_database_path_takes_precedence_over_database_alias(monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", "/tmp/garuda-path.sqlite3")
    monkeypatch.setenv("DATABASE", "/tmp/garuda-alias.sqlite3")
    settings = Settings(_env_file=None, bot_token="x" * 30)
    assert settings.database_path == "/tmp/garuda-path.sqlite3"


def test_command_ui_image_variables_are_loaded(monkeypatch):
    monkeypatch.setenv("START_IMAGE_URL", "https://example.com/start.jpg")
    monkeypatch.setenv("PING_IMAGE_URL", "https://example.com/ping.jpg")
    monkeypatch.setenv("HELP_IMAGE_URL", "https://example.com/help.jpg")
    settings = Settings(_env_file=None, bot_token="x" * 30)
    assert settings.start_image_url == "https://example.com/start.jpg"
    assert settings.ping_image_url == "https://example.com/ping.jpg"
    assert settings.help_image_url == "https://example.com/help.jpg"


def test_youtube_cookies_variable_is_loaded(monkeypatch):
    cookie_text = "# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t0\tTEST\tvalue"
    monkeypatch.setenv("YOUTUBE_COOKIES", cookie_text)
    settings = Settings(_env_file=None, bot_token="x" * 30)
    assert settings.youtube_cookies == cookie_text


def test_log_group_id_is_optional(monkeypatch):
    monkeypatch.delenv("LOG_GROUP_ID", raising=False)
    settings = Settings(_env_file=None, bot_token="x" * 30)
    assert settings.log_group_id is None


def test_log_group_id_is_loaded_as_integer(monkeypatch):
    monkeypatch.setenv("LOG_GROUP_ID", "-1001234567890")
    settings = Settings(_env_file=None, bot_token="x" * 30)
    assert settings.log_group_id == -1001234567890


def test_support_links_are_loaded_from_environment(monkeypatch):
    monkeypatch.setenv("SUPPORT_GROUP_URL", "https://t.me/garuda_support")
    monkeypatch.setenv("SUPPORT_CHANNEL_URL", "https://t.me/garuda_updates")
    settings = Settings(_env_file=None, bot_token="x" * 30)
    assert settings.support_group_url == "https://t.me/garuda_support"
    assert settings.support_channel_url == "https://t.me/garuda_updates"

def test_music_empty_queue_timeout_defaults_to_sixty_seconds(monkeypatch):
    monkeypatch.delenv("MUSIC_EMPTY_QUEUE_TIMEOUT", raising=False)
    settings = Settings(_env_file=None, bot_token="x" * 30)
    assert settings.music_empty_queue_timeout == 60


def test_music_empty_queue_timeout_is_configurable(monkeypatch):
    monkeypatch.setenv("MUSIC_EMPTY_QUEUE_TIMEOUT", "90")
    settings = Settings(_env_file=None, bot_token="x" * 30)
    assert settings.music_empty_queue_timeout == 90


def test_support_group_id_is_loaded_as_integer(monkeypatch):
    monkeypatch.setenv("SUPPORT_GROUP_ID", "-1001234567890")
    settings = Settings(_env_file=None, bot_token="x" * 30)
    assert settings.support_group_id == -1001234567890


def test_railway_trial_end_date_is_loaded(monkeypatch):
    monkeypatch.setenv("RAILWAY_TRIAL_END_DATE", "2027-01-31")
    settings = Settings(_env_file=None, bot_token="x" * 30)
    assert settings.railway_trial_end_date == "2027-01-31"
