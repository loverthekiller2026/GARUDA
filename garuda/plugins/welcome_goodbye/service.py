from __future__ import annotations

import html
import re

_PLACEHOLDER = re.compile(r"\{(first_name|full_name|username|user_id|chat_title)\}")


def render_template(template: str, *, first_name: str, full_name: str, username: str, user_id: int, chat_title: str) -> str:
    values = {
        "first_name": html.escape(first_name),
        "full_name": html.escape(full_name),
        "username": html.escape(username),
        "user_id": str(user_id),
        "chat_title": html.escape(chat_title),
    }
    return _PLACEHOLDER.sub(lambda match: values[match.group(1)], template)
