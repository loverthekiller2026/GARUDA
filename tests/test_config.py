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
