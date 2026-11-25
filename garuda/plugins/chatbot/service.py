from __future__ import annotations

import aiohttp
import aiosqlite


SYSTEM_PROMPT = (
    "You are GARUDA, a friendly and respectful Telegram group companion. "
    "You can converse naturally in Malayalam, Manglish, English, Tamil, and Hindi. "
    "Reply in the same language and script style the user uses. Be concise, warm, "
    "helpful, and do not claim to be a human. If a request is unsafe, refuse briefly."
)


class ChatbotService:
    def __init__(self, settings, database_path: str):
        self.api_url = settings.chatbot_api_url
        self.api_key = settings.chatbot_api_key
        self.model = settings.chatbot_model
        self.database_path = database_path

    @property
    def configured(self) -> bool:
        return bool(self.api_url and self.api_key and self.model)

    async def generate(self, chat_id: int, prompt: str) -> str:
        if not self.configured:
            raise RuntimeError("Chatbot API is not configured. Set CHATBOT_API_URL, CHATBOT_API_KEY and CHATBOT_MODEL.")
        async with aiosqlite.connect(self.database_path) as db:
            cursor = await db.execute(
                "SELECT role, content FROM chatbot_messages WHERE chat_id=? ORDER BY id DESC LIMIT 12",
                (chat_id,),
            )
            history = list(reversed(await cursor.fetchall()))

        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        messages.extend({"role": role, "content": content} for role, content in history)
        messages.append({"role": "user", "content": prompt})

        timeout = aiohttp.ClientTimeout(total=45, connect=10)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(
                self.api_url,
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                json={"model": self.model, "messages": messages, "temperature": 0.7, "max_tokens": 700},
            ) as response:
                if response.status != 200:
                    detail = (await response.text())[:400]
                    raise RuntimeError(f"AI provider HTTP {response.status}: {detail}")
                data = await response.json(content_type=None)

        try:
            answer = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("AI provider returned an unsupported response format.") from exc
        if isinstance(answer, list):
            answer = "".join(
                str(part.get("text", "")) if isinstance(part, dict) else str(part)
                for part in answer
            )
        answer = str(answer).strip()
        if not answer:
            raise RuntimeError("AI provider returned an empty answer.")

        async with aiosqlite.connect(self.database_path) as db:
            await db.execute(
                "INSERT INTO chatbot_messages(chat_id, role, content) VALUES(?, 'user', ?)",
                (chat_id, prompt[:4000]),
            )
            await db.execute(
                "INSERT INTO chatbot_messages(chat_id, role, content) VALUES(?, 'assistant', ?)",
                (chat_id, answer[:4000]),
            )
            await db.execute(
                "DELETE FROM chatbot_messages WHERE chat_id=? AND id NOT IN "
                "(SELECT id FROM chatbot_messages WHERE chat_id=? ORDER BY id DESC LIMIT 40)",
                (chat_id, chat_id),
            )
            await db.commit()
        return answer
