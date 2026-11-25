from aiogram import Router, F
from aiogram.types import CallbackQuery

router = Router(name="start_callbacks")

@router.callback_query(F.data.startswith("start:"))
async def start_menu_callback(callback: CallbackQuery) -> None:
    section = callback.data.split(":", 1)[1]
    descriptions = {
        "management": "🛡 <b>Group Management</b>\nModeration tools are being integrated and tested.",
        "music": "🎵 <b>Music & Radio</b>\nMusic integration requires verified Shruthi API documentation.",
        "ai": "🧠 <b>AI Features</b>\nMultilingual AI and anti-fraud workflows are planned for integration.",
        "games": "🎮 <b>Games</b>\nChess, Ludo, UNO and card games are in the product scope.",
        "help": "📚 <b>Help & Commands</b>\nCommand help will be published as each feature is implemented.",
        "about": "🦅 <b>GARUDA</b>\nAdvanced Telegram Group Management System.",
    }
    await callback.answer()
    if callback.message:
        await callback.message.answer(descriptions.get(section, "Unknown section."))
