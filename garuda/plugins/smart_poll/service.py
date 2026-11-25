from __future__ import annotations


def parse_poll_command(raw: str) -> tuple[str, list[str]]:
    parts = [part.strip() for part in raw.split("|")]
    if len(parts) < 3:
        raise ValueError("Format: question | option 1 | option 2")
    question, options = parts[0], parts[1:]
    if not question or len(question) > 300:
        raise ValueError("Question 1–300 characters ആയിരിക്കണം.")
    if not 2 <= len(options) <= 10:
        raise ValueError("2 മുതൽ 10 വരെ options നൽകണം.")
    if any(not option or len(option) > 100 for option in options):
        raise ValueError("ഓരോ option-ും 1–100 characters ആയിരിക്കണം.")
    if len({option.casefold() for option in options}) != len(options):
        raise ValueError("Duplicate options അനുവദിക്കില്ല.")
    return question, options
