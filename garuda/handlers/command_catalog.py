from __future__ import annotations

# Keep this user-facing catalogue aligned with commands registered by each plugin.
# Each entry lists implemented commands only; setup/permission notes are explicit.
COMMAND_CATALOG: tuple[tuple[str, str, str], ...] = (
    ("🛡️ Management", "/ban · /unban · /mute · /unmute · /kick · /purge\n/promote · /demote · /warn · /warnings · /resetwarns\n/gban · /ungban · /gbanlist", "Moderation commands require group admin, SUDO or Power User access. Bot admin rights are still required."),
    ("🎵 Music", "/play · /vplay · /gplay · /pause · /resume · /skip · /stop\n/queue · /download · /karaoke · /radio", "Play music, control voice chat, view queue, download audio and use radio."),
    ("🔊 VC Management", "/vcguard on|off|status · /vcguard action warn|kick|ban", "Configure voice-chat participant guard and its moderation action."),
    ("🧹 Spam Words", "/spamfilter on|off|status\n/addbadword WORD · /delbadword WORD · /badwords", "Configure the group word filter and its word list."),
    ("👋 Welcome & Goodbye", "/setwelcome TEXT · /setgoodbye TEXT\n/welcome on|off|status · /goodbye on|off|status", "Configure automatic join and leave messages."),
    ("🗳️ Smart Poll & Election", "/poll QUESTION | OPTION A | OPTION B\n/election QUESTION | OPTION A | OPTION B\n/pollinfo · /pollclose", "Create and manage group polls and elections."),
    ("🎫 Help Desk", "/ticketsetup · /ticket MESSAGE · /mytickets\n/ticketmsg · /ticketreply · /ticketclose", "Set up support tickets; users open tickets through the bot DM."),
    ("👥 Inactive Members", "/inactive on|off|status", "Configure inactive-member monitoring and warnings."),
    ("🧠 Multilingual Chat Bot", "/chatbot on|off|status · /chatreset", "In private chat, send a message directly. In groups, enable chatbot first."),
    ("🗞️ News Feeds", "/news on|off|list\n/news add URL · /news remove URL", "Manage RSS feed subscriptions for the group."),
    ("📊 Group Intelligence", "/intelligence on|off|status · /groupstats · /topmembers", "View group activity and member insights."),
    ("🕵️ AI Anti-Fraud", "/antifraud on|off|status\n/antifraud action warn|delete|ban\n/trustdomain add DOMAIN · /trustdomain remove DOMAIN", "Configure scam and suspicious-link detection."),
    ("🎮 Games", "/games · /chess · /ludo · /uno · /cards · /blackjack", "Start multiplayer games and Blackjack."),
    ("📡 SM Feed", "/smfeed", "Configure and manage connected social-media feed publishing."),
    ("⭐ SUDO Management", "/addsudo USER_ID · /delsudo USER_ID\n/sudolist · /sudoinfo USER_ID", "Only hardcoded Power Users can manage dynamic SUDO users."),
)

GENERAL_COMMANDS = (
    "⚙️ General: /start · /help · /commands · /about · /ping\n"
    "🚀 Railway owner-only: /restart · /redeploy"
)


def build_command_catalog_text() -> str:
    sections = ["📚 <b>GARUDA — ALL PLUGIN COMMANDS</b>", "━━━━━━━━━━━━━━━━━━━━", GENERAL_COMMANDS]
    for name, commands, description in COMMAND_CATALOG:
        sections.extend(("", f"<b>{name}</b>", f"<code>{commands}</code>", description))
    sections.extend(("", "<i>Commands that change group settings are restricted to authorized admins. The bot must have the required Telegram permissions.</i>"))
    return "\n".join(sections)
