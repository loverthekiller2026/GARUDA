from __future__ import annotations

from urllib.parse import urlsplit

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from ..config import Settings

# slug, button title, commands, explanation
COMMAND_CATALOG: tuple[tuple[str, str, str, str], ...] = (
    ("management", "🛡 Management", "/ban · /unban · /mute · /unmute · /kick · /purge\n/promote · /demote · /warn · /warnings · /resetwarns\n/gban · /ungban · /gbanlist", "Group moderation. Admin, SUDO or hardcoded Power User access is required for eligible commands. Promotion/demotion remains restricted to group admins and hardcoded Power Users."),
    ("music", "🎵 Music", "Music · Video · Radio", "Open the Music, Video or Radio command section."),
    ("vc", "🔊 VC Management", "/vcguard on|off|status\n/vcguard action warn|ban", "Configure voice-chat participant protection and choose whether violators receive a warning or ban."),
    ("spam", "🧹 Spam Words", "/spamfilter on|off|status\n/addbadword WORD · /delbadword WORD · /badwords", "Enable the group word filter and manage its blocked-word list."),
    ("security", "🛡 Group Security", "/security on|off|status\n/security flood on|off\n/security raid on|off\n/security captcha on|off", "Configure anti-flood rate limiting, automatic raid lockdown and CAPTCHA verification for new members."),
    ("welcome", "👋 Welcome &amp; Goodbye", "/setwelcome TEXT · /setgoodbye TEXT\n/welcome on|off|status · /goodbye on|off|status", "Customize automatic welcome and goodbye messages."),
    ("polls", "🗳 Smart Poll & Election", "/poll QUESTION | OPTION A | OPTION B\n/election QUESTION | OPTION A | OPTION B\n/pollinfo · /pollclose", "Create and manage polls and elections in your group."),
    ("joinsafety", "🛡 Join Safety", "/joinsafety on|off|status", "Screen join requests for explicit profile text and suspicious name patterns. Optional vision screening can inspect profile photos and send privacy advisories.") ,
    ("tickets", "🎫 Help Desk", "/ticket MESSAGE · /mytickets\n/ticketmsg · /ticketreply · /ticketclose\n/ticketsetup (bot owner only)", "Users can open support tickets in the bot's DM. Initial support-group setup is bot-owner-only."),
    ("complaints", "📄 Complaint & Applications", "/complaint · /previewcomplaint · /editcomplaint\n/cancelcomplaint · /mycomplaints\n/caseaction ID details (support admins)", "Applicants can choose anonymous or normal reporting. GARUDA generates a reviewable PDF and submits it only after applicant confirmation; up to three evidence screenshots are supported."),
    ("inactive", "👥 Inactive Members", "/inactive on|off|status · /inactive check", "Configure inactive-member monitoring and run a manual inactivity check."),
    ("chatbot", "🧠 Multilingual Chat Bot", "/chatbot on|off|status · /chatreset", "In private chat, send a message directly. In groups, an admin must enable the chatbot first."),
    ("intelligence", "📊 Group Intelligence", "/intelligence on|off|status · /groupstats · /topmembers", "View group activity statistics and member insights."),
    ("antifraud", "🕵️ AI Anti-Fraud", "/antifraud on|off|status\n/antifraud action warn|delete\n/trustdomain add DOMAIN\n/trustdomain remove DOMAIN · /trustdomain list", "Detect suspicious links and scam attempts. Supported actions are warn and delete."),
    ("games", "🎮 Games", "/games · /chess · /ludo · /uno · /cards", "Start interactive multiplayer games. Blackjack is available through /cards."),
    ("smfeed", "📡 SM Feed", "/smfeed", "Manage connected social-media feed publishing."),
    ("sudo", "⭐ SUDO Management", "/addsudo USER_ID · /delsudo USER_ID\n/sudolist · /sudoinfo USER_ID", "Only hardcoded Power Users can add, remove, list or inspect dynamic SUDO users."),
    ("general", "⚙️ General & Owner", "/start · /help · /commands · /about · /ping\n/railway · /restart · /redeploy (bot owner only)", "Basic bot commands. Railway trial status, restart and redeploy are available only to the configured bot owner."),
)


def _valid_button_url(value: str | None) -> str | None:
    """Return a Telegram-compatible HTTP(S) URL; never treat a chat ID as a URL."""
    if not value:
        return None
    candidate = value.strip()
    try:
        parsed = urlsplit(candidate)
    except ValueError:
        return None
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return candidate


def build_support_buttons() -> list[InlineKeyboardButton]:
    settings = Settings()
    buttons = []
    group_url = _valid_button_url(settings.support_group_url)
    channel_url = _valid_button_url(settings.support_channel_url)
    if group_url:
        buttons.append(InlineKeyboardButton(text="👥 Support Group", url=group_url))
    if channel_url:
        buttons.append(InlineKeyboardButton(text="📢 Support Channel", url=channel_url))
    return buttons


def build_plugin_help_keyboard() -> InlineKeyboardMarkup:
    rows = []
    for index in range(0, len(COMMAND_CATALOG), 2):
        row = [
            InlineKeyboardButton(text=entry[1], callback_data=f"help:plugin:{entry[0]}")
            for entry in COMMAND_CATALOG[index:index + 2]
        ]
        rows.append(row)
    support_buttons = build_support_buttons()
    if support_buttons:
        rows.append(support_buttons)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_plugin_help_text() -> str:
    return (
        "📚 <b>GARUDA HELP CENTRE</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Choose a plugin below to view its commands and usage."
    )


def build_plugin_detail(slug: str) -> str | None:
    for entry_slug, title, commands, description in COMMAND_CATALOG:
        if entry_slug == slug:
            return (
                f"{title}\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"<code>{commands}</code>\n\n"
                f"{description}"
            )
    return None


def build_plugin_back_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Back to all plugins", callback_data="help:home")]
    ])


MUSIC_HELP_SECTIONS: dict[str, tuple[str, str]] = {
    "music": (
        "🎵 <b>MUSIC COMMANDS</b>\n━━━━━━━━━━━━━━━━━━━━\n"
        "<code>/play</code> · <code>/pause</code> · <code>/resume</code> · <code>/skip</code> · <code>/stop</code>\n"
        "<code>/queue</code> · <code>/download</code> · <code>/karaoke</code>\n<code>/remote enable</code> (group) · <code>/remote</code> (PM)",
        "Search and play audio, control playback and manage the queue. Group playback controls are restricted to admins. For PM remote control, an admin first runs <code>/remote enable</code> in the group; then use <code>/remote</code> in PM and send <code>/play song name</code>."
    ),
    "video": (
        "🎬 <b>VIDEO COMMANDS</b>\n━━━━━━━━━━━━━━━━━━━━\n"
        "<code>/stream</code> · <code>/vsong</code> · <code>/gplay</code>",
        "Play or stream video in the Telegram voice chat."
    ),
    "radio": (
        "📻 <b>RADIO COMMANDS</b>\n━━━━━━━━━━━━━━━━━━━━\n"
        "<code>/stations</code> · <code>/addstation Name | URL</code>\n"
        "<code>/radio 1</code> · <code>/radio Station Name</code> · <code>/radio URL</code>\n"
        "<code>/nowplaying</code> · <code>/stopradio</code>",
        "Browse available stations, add a custom HTTP(S) stream and control radio playback."
    ),
}


def build_music_menu_text() -> str:
    return (
        "🎵 <b>MUSIC PLUGIN</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Choose a section to view its commands."
    )


def build_music_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🎵 Music", callback_data="help:music:music"),
            InlineKeyboardButton(text="🎬 Video", callback_data="help:music:video"),
            InlineKeyboardButton(text="📻 Radio", callback_data="help:music:radio"),
        ],
        [InlineKeyboardButton(text="⬅️ Back to all plugins", callback_data="help:home")],
    ])


def build_music_category(slug: str) -> str | None:
    section = MUSIC_HELP_SECTIONS.get(slug)
    if section is None:
        return None
    commands, description = section
    return f"{commands}\n\n{description}"


def build_music_category_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Back to Music sections", callback_data="help:plugin:music")],
        [InlineKeyboardButton(text="⬅️ Back to all plugins", callback_data="help:home")],
    ])
