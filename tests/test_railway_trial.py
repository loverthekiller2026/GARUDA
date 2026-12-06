from datetime import datetime
from zoneinfo import ZoneInfo

from garuda.handlers.railway_trial import build_trial_status


IST = ZoneInfo("Asia/Kolkata")


def test_trial_countdown_shows_remaining_time():
    now = datetime(2026, 12, 6, 12, 0, tzinfo=IST)
    result = build_trial_status("2026-12-08", now)
    assert "Trial Active" in result
    assert "2 ദിവസം" in result
    assert "2026-12-08" in result


def test_trial_countdown_reports_expired_date():
    now = datetime(2026, 12, 7, 0, 0, tzinfo=IST)
    result = build_trial_status("2026-12-06", now)
    assert "Trial Expired" in result


def test_trial_countdown_handles_missing_or_invalid_date():
    assert "Not Configured" in build_trial_status(None)
    assert "format തെറ്റാണ്" in build_trial_status("not-a-date")
