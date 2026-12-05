from .base import Plugin, PluginInfo

# Product scope: user-approved plugins. Registry entries are intentionally
# not advertised as implemented until their handlers and tests are complete.
PLUGIN_CATALOG = (
    PluginInfo("management", "Management", "Ban, unban, mute, unmute, kick, gban, purge, promote and demote."),
    PluginInfo("music", "Music", "Shruthi API-based YouTube search, extraction, downloads and voice-chat playback; karaoke and Kerala Malayalam radio."),
    PluginInfo("vc_management", "VC Management", "Voice-chat participant access checks and admin alerts."),
    PluginInfo("chatbot", "Multilingual Chat Bot", "Malayalam, English, Tamil and Hindi conversations."),
    PluginInfo("sm_feed", "SM FEED", "Post new uploads from connected social accounts."),
    PluginInfo("spam_words", "Spam Words", "Detect and remove abusive or unwanted words."),
    PluginInfo("inactive_members", "Inactive Members Warning", "Warn members after more than seven days without messages."),
    PluginInfo("games", "Games", "Chess, Ludo, UNO and playing cards."),
    PluginInfo("welcome_goodbye", "Welcome & Goodbye", "Custom join and leave messages."),
    PluginInfo("group_intelligence", "Smart Group Intelligence", "Group activity and member insights."),
    PluginInfo("anti_fraud", "AI Anti-Fraud & Scam Detector", "Detect suspicious links, scams and impersonation."),
    PluginInfo("smart_poll", "Smart Poll & Election", "Polls, voting and election workflows."),
    PluginInfo("help_desk", "Help Desk & Ticket System", "Private support tickets and admin replies."),
    PluginInfo("join_safety", "Join Request & Profile Safety", "Screen join requests and profile metadata; optional image moderation and privacy advisories."),
    PluginInfo("group_security", "Group Security", "Anti-flood rate limiting, automatic anti-raid lockdown and new-member CAPTCHA verification."),
    PluginInfo("complaint_applications", "Complaint & Application Management", "Private PDF applications with up to three evidence screenshots and support-admin review."),
)
