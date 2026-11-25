from pathlib import Path


def test_private_start_ui_contains_brand_and_sections():
    source = Path("garuda/handlers/start.py").read_text(encoding="utf-8")
    assert "GARUDA CONTROL CENTRE" in source
    assert "InlineKeyboardMarkup" in source
    assert "CommandStart" in source
