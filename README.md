
<h1 align="center">🦅 GARUDA 🦅</h1>
<div align="center">

<img src="https://files.catbox.moe/4rj106.png" alt="ShizuMusic" width="80%">
<p align="center">
  <b>ADVANCED TELEGRAM GROUP MANAGEMENT & VOICE CHAT PLAYER</b>
</p>
</dev>
<p align="center">
  <i>"To Not Show The Power"</i>
</p>

<p align="center">
  <b>Built & Managed by GPT and Team PANDAVAAS</b>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Platform-Telegram-blue?style=for-the-badge&logo=telegram">
  <img src="https://img.shields.io/badge/Technology-Advanced%20Python-yellow?style=for-the-badge&logo=python">
  <img src="https://img.shields.io/badge/Project-GARUDA-orange?style=for-the-badge">
</p>

<h2 align="center">⚡ POWER BEYOND LIMITS ⚡</h2>

GARUDA is an advanced Telegram Group Management and Voice Chat Player Bot, designed to deliver powerful group protection, intelligent moderation, automation, and seamless voice chat music playback.

<p align="center">  
🚀 Core Capabilities
<br>
🛡️ Smart Group Protection
<br>
👥 Advanced Group Management
<br>
🎵 Voice Chat Music Player with Queue
<br>
🤖 AI-Powered Group Intelligence
<br>
🚫 Anti-Spam & Anti-Fraud Protection
<br>
⚙️ Automated Moderation & Filters
<br>
📊 Group Analytics & Insights
<br>
🔥 Advanced Plugin Architecture
<br>
👑 Development Team
</br>
Built and Managed by GPT and Team PANDAVAAS
</p>

<p align="center">
  <b>GARUDA — THE ULTIMATE TELEGRAM BOT</b>
</p>

<p align="center">
  <i>Power Beyond Limits...</i>
</p>
## Remote voice-chat control

Group admins can register a group with `/remote enable` and disable it with `/remote disable`. In a private chat, `/remote` lists only registered groups where the user is a group admin (or a hardcoded Power User). Select a group to view its player and use the inline controls, or send `/play song name`, `/vplay song name`, `/pause`, `/resume`, `/skip`, `/stop` or `/queue` in the bot PM. The bot's presence and the caller's permission are rechecked for every remote action. Remote group registrations are stored in SQLite and survive restarts when the Railway volume is persistent.

## Project status

The repository contains the application foundation, SQLite initialization, a private-DM `/start` menu, and separate package directories for all 13 plugins. The Music plugin now includes YouTube search, Shruthi API downloads, voice-chat audio/video playback, queue controls, audio download, FFmpeg-based karaoke approximation, and a Kerala radio station catalogue. Management (including shared group-ban registry), VC Guard, Spam Words, Welcome & Goodbye, Smart Poll, Help Desk, Inactive Members, multilingual Chat Bot, Smart Group Intelligence, and Anti-Fraud have initial implementations. Games now has interactive Chess, Ludo, UNO and Blackjack flows; SM Feed has an official-API-only polling implementation for YouTube, Instagram Professional accounts and Facebook Pages; it requires the corresponding API credentials and account permissions. Do not call the bot production-ready until automated tests, dependency/API checks, and live Telegram voice-chat tests pass.

## Stack

- Python 3.12, aiogram 3
- SQLite (persist it on a Railway Volume)
- Pyrogram MTProto client for the Music plugin's user-client connection
- Docker / Railway

## Plugin packages

1. `management/` — ban, unban, mute, unmute, kick, global ban, purge, promote, demote
2. `music/` — YouTube-only search; Shruthi API extraction/download/playback; VC music/video; karaoke; Kerala Malayalam-only radio
3. `vc_management/` — voice-chat participant checks and admin alerts
4. `chatbot/` — Malayalam, English, Tamil and Hindi chat
5. `sm_feed/` — connected social-account upload feeds
6. `spam_words/` — abusive-word filtering and message cleanup
8. `inactive_members/` — warning after more than seven days without messages
9. `games/` — chess, Ludo, UNO and playing cards
10. `welcome_goodbye/` — member join/leave messages
11. `group_intelligence/` — group activity insights
12. `anti_fraud/` — AI scam and fraud detection
13. `smart_poll/` — polls and elections
14. `help_desk/` — support tickets
15. `join_safety/` — join-request screening and profile privacy checks

## Railway deployment variables

Create a Railway project from this GitHub repository and deploy from **main**. In the Railway service, open **Variables** and add:

| Variable | Required | Where to get it / purpose |
|---|---|---|
| `BOT_TOKEN` | Yes | Create a bot with Telegram's official **@BotFather** using `/newbot`, then copy its API token. |
| `BOT_OWNER_ID` | Required for owner controls and Help Desk setup | Your numeric Telegram user ID. Only this owner can use `/restart` and `/redeploy` from groups or bot DM, and set the global support group with `/ticketsetup`. Obtain it from a trusted Telegram ID utility bot and verify the returned ID. |
| `SUPPORT_GROUP_ID` | Optional lifecycle alerts | Numeric ID of the support group where GARUDA posts `BOT ONLINE` startup diagnostics and a `RESTARTING` notice before owner-triggered Railway restarts. Add GARUDA to the group and allow it to send messages. |
| `RAILWAY_API_TOKEN` | Railway controls | A Railway Project Token scoped to the GARUDA environment; keep it secret. It permits deployment operations for that environment. |
| `RAILWAY_SERVICE_ID` | Railway controls | The GARUDA bot service ID (not the SQLite/database service). |
| `RAILWAY_ENVIRONMENT_ID` | Railway controls | The Railway environment ID containing the GARUDA bot service. |\n| `RAILWAY_TRIAL_END_DATE` | Optional trial countdown | Copy the Free Trial expiry date from Railway Dashboard → Billing/Usage in `YYYY-MM-DD` format. The owner-only `/railway` command counts down to the end of that date in India Standard Time. This is a manually configured date, not a live billing API value. |
| `DATABASE_PATH` (or `DATABASE`) | Yes on Railway | Set `/data/garuda.sqlite3`. `DATABASE_PATH` is preferred; `DATABASE` is accepted as an alias if that is the variable name you already use. If both are set, `DATABASE_PATH` wins. Attach a Railway Volume mounted at `/data`; without persistent storage SQLite data can be lost when the container is replaced. |
| `LOG_LEVEL` | Optional | Usually `INFO`; use `DEBUG` only temporarily for troubleshooting. |\n| `LOG_GROUP_ID` | Optional | Numeric Telegram group/supergroup ID (usually starts with `-100`). Add GARUDA to that group and allow it to send messages. Sends only selected security/activity events (BAN, GBAN, MUTE, `/start`, and bot-added-to-group) to that group. Other application logs remain in Railway stdout. Leave empty to disable Telegram activity notifications. |
| `START_IMAGE_URL` | Optional | Direct, publicly accessible image URL shown with `/start` in private chat. |
| `PING_IMAGE_URL` | Optional | Direct, publicly accessible image URL shown with `/ping`. |
| `HELP_IMAGE_URL` | Optional | Direct, publicly accessible image URL shown with `/help` in private and group chats. |
| `CHATBOT_API_URL` | Chat Bot | OpenAI-compatible chat-completions endpoint from your chosen AI provider. |
| `CHATBOT_API_KEY` | Chat Bot | API key issued by that provider; keep it secret. |
| `CHATBOT_MODEL` | Chat Bot | Exact model identifier supported by the provider. |
| `PROFILE_SAFETY_API_URL` | Optional Join Safety | OpenAI-compatible chat-completions endpoint for vision moderation. Without all three PROFILE_SAFETY variables, profile photos are not analyzed. |
| `PROFILE_SAFETY_API_KEY` | Optional Join Safety | API key for the vision provider; keep it secret in Railway Variables. Profile photos are sent to this provider for analysis. |
| `PROFILE_SAFETY_MODEL` | Optional Join Safety | Vision-capable model identifier that accepts image data URLs. |
| `SMFEED_YOUTUBE_API_KEY` | SM Feed | Google Cloud Console: enable YouTube Data API v3 and create an API key. |
| `SMFEED_INSTAGRAM_ACCESS_TOKEN` | SM Feed | Instagram User access token for the connected Professional (Business/Creator) account, with `instagram_business_basic`. This reads media from the authorized account, not arbitrary personal accounts. |
| `SMFEED_FACEBOOK_PAGE_ACCESS_TOKEN` | SM Feed | Page access token from a Meta app; reading Page-owned feed posts requires `pages_read_engagement`, `pages_read_user_content`, and the required Page task/access. Public Pages you do not manage require Meta's Page Public Content Access feature. |
| `META_GRAPH_API_VERSION` | SM Feed | Meta Graph API version; default `v27.0`. |
| `MUSIC_EMPTY_QUEUE_TIMEOUT` | Optional Music | Seconds to wait after the music queue becomes empty before the userbot leaves the voice chat. Default `60`; set `0` to leave immediately. If radio was playing before a song request, the station resumes when the song queue finishes. |\n| `YOUTUBE_COOKIES` | Optional Music fallback | Netscape-format cookie export contents for yt-dlp when YouTube blocks unauthenticated requests. Store as a Railway secret; cookies expire and may need replacement. |
| `PYROGRAM_API_ID` | Music + VC Guard | Get your own Telegram API ID at **https://my.telegram.org** under API development tools. |
| `PYROGRAM_API_HASH` | Music + VC Guard | The API hash shown beside the API ID at **https://my.telegram.org**. Treat it as a secret. |
| `PYROGRAM_SESSION_STRING` | Music + VC Guard | Generate a Pyrogram StringSession locally with a trusted session generator using your own Telegram account. Put the resulting string directly into Railway Variables. Never share it; it grants access to that Telegram account. |

### Pyrogram session policy for Music and VC Guard
- To get shruthi api - Use https://dash.shrutibots.in/
- Use **Pyrogram StringSession only** for the user-client login.
- Do not create, upload, or depend on a `.session` file.
- Optional YouTube authentication: set `YOUTUBE_COOKIES` to the contents of a Netscape-format cookie export in Railway Variables. GARUDA writes it to a short-lived, owner-only temporary file for yt-dlp and deletes that file after each download attempt. Cookies can expire or be revoked; they are not permanent. Never commit or share cookie contents.
- `PYROGRAM_API_ID`, `PYROGRAM_API_HASH`, and `PYROGRAM_SESSION_STRING` are separate credentials; the session string does not replace the API ID/hash.
- Generate the session locally, keep it private, and add it directly to Railway Variables. Never commit it to GitHub.
- The current Music implementation uses the Shruthi `/download` endpoint and its `url`, `type`, and `api_key` query parameters as found in the supplied ShizuMusic implementation. Keep the key only in Railway Variables; never hardcode it or commit it.

### Central Telegram log group\n\nSet `LOG_GROUP_ID` to a private Telegram group/supergroup ID to receive only selected activity notifications: successful `/ban`, `/gban`, and `/mute` actions (including the actor, target user, and group), users who send `/start` to GARUDA, and who added GARUDA to a group. Ordinary `INFO`, `DEBUG`, `WARNING`, and error logs are not forwarded to Telegram; they remain available in Railway/container stdout. Add the bot to the log group and allow it to send messages. Activity notifications use a bounded queue so Telegram delivery does not block bot operation.\n\n### Owner-only Railway commands

- `/restart` — restart the existing GARUDA deployment without rebuilding it.
- `/redeploy` — create a new deployment using the service's currently configured source/commit.

Both commands work in groups and in GARUDA's private DM, but only the numeric `BOT_OWNER_ID` can run them. Configure `RAILWAY_API_TOKEN`, `RAILWAY_SERVICE_ID`, and `RAILWAY_ENVIRONMENT_ID` in Railway Variables. Use a Project Token scoped to the target environment; never put the token in Telegram messages or commit it to GitHub. Restart briefly interrupts the bot. Redeploy does not pull a newer GitHub commit by itself.

## Railway storage

Add a Railway Volume to the bot service and mount it at `/data`. Set either `DATABASE_PATH=/data/garuda.sqlite3` (recommended) or `DATABASE=/data/garuda.sqlite3`. If both are present, `DATABASE_PATH` takes priority. At startup GARUDA creates the parent directory, SQLite database file, and all required tables automatically. Back up the volume before migrations or destructive database operations.

## Local development

1. Copy `.env.example` to `.env`.
2. Fill in `BOT_TOKEN`; optionally add the owner ID.
3. Install dependencies: `pip install -r requirements.txt`.
4. Run: `python -m garuda`.

## Tests

Run `pytest -q`. GitHub Actions is configured to run tests on pushes to `main`. A green workflow is required before considering a change verified.

## Security

Never commit `.env`, bot tokens, API hashes, Pyrogram session strings, user session files, or cookies. If a token/session is exposed, revoke it using the relevant Telegram account controls and generate a replacement.


## Music plugin (Plugin 2)

The Music plugin ports the Shruthi download contract used by the private
`loverthekiller2026/ShizuMusic` repository without changing its endpoint or
query parameter names:

- YouTube search: `py-yt-search` (YouTube only)
- Audio: `GET {SHRUTHI_API_URL}/download?url={video_id}&type=audio&api_key={key}`
- Video: `GET {SHRUTHI_API_URL}/download?url={video_id}&type=video&api_key={key}`
- Live streams: the currently documented Shruthi API contract exposes finite audio/video downloads only; it does not expose a live manifest/stream-resolution endpoint. `/stream` therefore resolves live URLs with yt-dlp directly and uses `YOUTUBE_COOKIES` when YouTube requires authentication.
- Voice playback: Pyrogram StringSession + PyTgCalls
- Commands: `/play`, `/vplay`, `/gplay`, `/stream`, `/download`, `/karaoke`, `/radio`, `/stations`, `/addstation Name | URL`, `/nowplaying`, `/stopradio`, `/pause`, `/resume`, `/skip`, `/stop`, `/queue`\n\n- Built-in Kerala radio stations plus the Club FM, Nammude Radio, Ente Radio and Akasavani presets from `Vc-Radio`.
- Group admins can add custom stations with `/addstation Name | https://stream-url`; stations are stored in SQLite and survive redeploys when the Railway `/data` volume is mounted.
- `/stations` lists built-in and custom stations; `/radio <id/name/URL>` plays or switches; `/nowplaying` shows the live station; `/stopradio` stops radio without disconnecting the userbot from the voice chat.

Railway variables for this plugin:

- `PYROGRAM_API_ID`, `PYROGRAM_API_HASH`: create at https://my.telegram.org
- `PYROGRAM_SESSION_STRING`: generate a Pyrogram StringSession locally; store only in Railway Variables
- `SHRUTHI_API_URL`: defaults to `https://api01.shrutibots.site`
- `SHRUTHI_API_KEY`: obtain from the Shruthi API provider bot `@SHRUTIAPIBOT`
- `MUSIC_DOWNLOAD_DIR`: set `/data/music` in Railway Variables; attach a Railway Volume mounted at `/data`

The API key is intentionally read from an environment variable instead of being
copied into source code. If YouTube returns an anti-bot challenge, GARUDA can optionally use `YOUTUBE_COOKIES` for the yt-dlp fallback. This does not repair Shruthi API server-side HTTP 500 errors, and YouTube may still reject expired or revoked cookies. The assistant account must be a member of the target
group and have permission to join/manage its voice chat. The bot itself must
also be present in the group. Keep the StringSession and API key private.


### Additional Music commands

- `/play <song or YouTube URL>` — audio-only playback in the group voice chat.
- `/stream <live URL>` — start a supported live source in the voice chat with video and audio; use the player button to switch to audio-only or back to video. YouTube Live page URLs and direct HLS/MP4 URLs are supported when the source exposes a compatible stream.
- `/vplay <song or YouTube URL>` — audio + video playback in the group voice chat.
- `/gplay <song or YouTube URL>` — send a native Telegram video message to the group and stream that video's audio only into the voice chat. The group video is posted when its queue item starts; Telegram members use the native video player independently. `/gplay` uploads group videos through the Pyrogram assistant account (not the bot account) and accepts files up to 300 MB; the assistant account must be a member of the group.
- `/download <song or YouTube URL>` — search YouTube and send the extracted audio file to the group.
- `/karaoke <song or YouTube URL>` — create an approximate instrumental using FFmpeg center-channel vocal cancellation. This is **not AI stem separation**; centered vocals are reduced, but vocals may remain and sound quality depends on the original mix.
- `/radio` — show the Kerala-origin Akashvani station list.
- `/radio thrissur`, `/radio kochi`, `/radio manjeri` — start a station in the group's voice chat.
- `/radio stop` — stop radio/music playback (group admin only).

The radio catalogue contains Kerala Akashvani/Prasar Bharati stations. Station names and Kerala state listings are cross-checked against the [official Akashvani live-radio directory](https://akashvani.gov.in/radio/live.php); direct HLS relay URLs are sourced from the [Akashvani station stream catalogue](https://github.com/codito/akashvani/blob/master/stations.json). Stream providers can change endpoints or availability, so each station still requires a live Telegram voice-chat check before production use.


## Voice Chat Guard (Plugin 3)

The VC Guard uses the Pyrogram user client (StringSession) to read active Telegram group-call participants through MTProto, then checks each participant against the bot's group membership list.

Commands (group admins only):

- `/vcguard on` — enable monitoring for this group.
- `/vcguard off` — disable monitoring.
- `/vcguard status` — show current settings.
- `/vcguard action warn` — post an alert with the participant's Telegram user ID.
- `/vcguard action ban` — attempt to ban non-members from the group; requires the bot's **Ban Users** admin permission.

**Important limitations:** this is detection after a participant appears in an active voice chat, not a pre-join gate. The monitor polls approximately every eight seconds and relies on Telegram returning the call participant list; hidden participant lists, MTProto errors, or API outages can prevent detection. A successful group ban does not constitute a guarantee that Telegram instantly removes an already-connected voice participant from every call client. Test this in a private test group before relying on automatic bans. The monitor needs the same Pyrogram API ID, API hash, and StringSession variables documented above. The user account represented by that StringSession must also be a member of each group it monitors; the bot itself must be a group admin.


## Spam Words (Plugin 6)

Group admins can configure a separate blocked-word list for each group:

- `/spamfilter on` / `/spamfilter off` / `/spamfilter status`
- `/addbadword <word or phrase>`
- `/delbadword <word or phrase>`
- `/badwords`

When enabled, messages containing an exact normalized blocked word or phrase are deleted. Admin messages and slash commands are exempt. The bot needs message-delete permission. This is a configurable phrase filter, not an AI moderation classifier; evasive spellings and context-dependent meanings may not be detected correctly.



## Group Security (Anti-Flood, Anti-Raid & CAPTCHA)

Enable the protections separately in each group with `/security on`. Use `/security status` to inspect them, or `/security off` to disable all three.

Commands:
- `/security on|off|status`
- `/security flood on|off`
- `/security raid on|off`
- `/security captcha on|off`

Default behavior:
- **Anti-Flood:** seven messages from one non-privileged member within eight seconds triggers message deletion and a 30-second restriction.
- **Anti-Raid:** eight joins within ten seconds triggers a five-minute group messaging lockdown. GARUDA stores the original default permissions and restores them automatically.
- **CAPTCHA:** each new non-bot member is restricted until they solve a simple arithmetic challenge. They have two minutes and three attempts; timeout or repeated failure removes the member.

GARUDA must be an administrator with **Delete Messages**, **Restrict Members**, and **Manage Chat Permissions** permissions. Telegram must deliver `chat_member` updates, which requires administrator status. Keep the Railway SQLite volume mounted so pending CAPTCHA and lockdown state can be recovered after a restart. Thresholds are fixed defaults in this release. This is automated mitigation, not a substitute for human admins; test in a private group first.

## Welcome & Goodbye (Plugin 10)

Group admins can configure custom member join/leave messages:

- `/setwelcome <message>`
- `/setgoodbye <message>`
- `/welcome on|off|status`
- `/goodbye on|off|status`

Supported placeholders: `{first_name}`, `{full_name}`, `{username}`, `{user_id}`, and `{chat_title}`. User-supplied placeholder values are HTML-escaped. Telegram must deliver `chat_member` updates, so the bot must be an administrator in the group.


## Smart Poll & Election (Plugin 13)

- `/poll Question | Option 1 | Option 2` — create an anonymous Telegram poll.
- `/election Question | Option 1 | Option 2` — create a non-anonymous election poll.
- `/pollclose` — reply to an open poll and close it (group admins only).
- `/pollinfo` — reply to a poll to display the vote counts currently available in that message update.

Telegram allows 2–10 options per poll. Election polls are non-anonymous, so voters' choices are visible according to Telegram's poll behavior.


## Help Desk & Ticket System (Plugin 14)

1. In the support group, a group admin sends `/ticketsetup` once.
2. Users open a private ticket with the bot: `/ticket describe your issue`.
3. Users can add details with `/ticketmsg ticket_id message`.
4. Support admins reply in the support group with `/ticketreply ticket_id message`.
5. Either the ticket owner (in DM) or a support-group admin can close it with `/ticketclose ticket_id`.
6. Users can view their last ten tickets with `/mytickets`.

The bot must be able to send messages in the support group and initiate private messages to users who have started the bot. A user can have at most three open tickets at a time.


## Inactive Members Warning (Plugin 8)

- `/inactive on` — start tracking messages from this point forward.
- `/inactive off` — disable tracking and warnings.
- `/inactive status` — show tracking state and number of tracked users.
- `/inactive check` — run a manual inactivity check (group admins only).

The scheduler warns tracked members after seven days without a message. Telegram Bot API does not provide a complete historical member activity list, so users who never sent a message after this feature was enabled cannot be reliably classified as inactive. This feature starts learning activity only after it is turned on.


## Multilingual Chat Bot (Plugin 4)

The Chat Bot supports Malayalam, Manglish, English, Tamil, and Hindi through an OpenAI-compatible chat-completions API.

- Private DM: send a normal text message to GARUDA.
- Group: an admin enables it with `/chatbot on`; members then reply to the bot or @mention it.
- `/chatbot off` / `/chatbot status` — control the group feature.
- `/chatreset` — clear the current private or group conversation history (group admin required in groups).

Configure `CHATBOT_API_URL`, `CHATBOT_API_KEY`, and `CHATBOT_MODEL` in Railway Variables. No provider or free quota is bundled; API pricing and limits depend on the provider you choose. The last 20 exchanges per chat are retained in SQLite, so do not use this feature for highly sensitive messages.



## Smart Group Intelligence (Plugin 11)

- `/intelligence on` / `/intelligence off` / `/intelligence status` — enable or disable analytics (admins only).
- `/groupstats` — seven-day message volume, active members, and daily activity bars.
- `/topmembers` — top ten members by message count over the last seven days.

Only message counts and user IDs are stored; message text is not collected. Tracking starts only after an admin enables the feature.


## AI Anti-Fraud & Scam Detector (Plugin 12)

- `/antifraud on|off|status` — enable or disable scanning (admins only).
- `/antifraud action warn` — report suspicious messages without deleting them (default).
- `/antifraud action delete` — attempt to delete flagged messages; bot needs delete-message permission.
- `/trustdomain add example.com`, `/trustdomain remove example.com`, `/trustdomain list` — manage per-group trusted domains.

The first pass uses URL/domain heuristics (shorteners, IP-address links, punycode, look-alike brand domains, and scam-style wording). If the optional Chat Bot API variables are configured, an AI review is requested only for messages already flagged by the heuristic pass. This is a risk signal, not a guarantee; keep the default WARN action until it has been tested with real group traffic.


### GARUDA Power Users and SUDO access

Three immutable Power User IDs are maintained directly in
`garuda/plugins/management/permissions.py`. They are source-controlled,
not Railway variables, and cannot be added or removed through Telegram
commands. Updating this list requires a source-code change and deployment.

Only these Power Users can manage dynamic SUDO access:

- `/addsudo USER_ID` — grant SUDO moderation access.
- `/delsudo USER_ID` — revoke dynamic SUDO access.
- `/sudolist` — list dynamic SUDO users.
- `/sudoinfo USER_ID` — inspect a user's access.

Dynamic SUDO entries are stored in the GARUDA SQLite database and survive
restarts/redeployments when the Railway Volume mounted at `/data` is retained.
SUDO users can run group moderation commands, including local moderation,
warnings, global bans, spam/anti-fraud controls, and VC Guard controls, without
being Telegram group admins. The bot must still have the corresponding Telegram
admin permissions in each group. Telegram's own restrictions on banning,
restricting, or promoting other admins/owners still apply.

SUDO users cannot add/remove SUDO users, alter the hardcoded Power User list,
or use owner-only Railway `/restart` and `/redeploy` commands. Promotion and
demotion of Telegram group admins remain restricted to group admins and
hardcoded Power Users.

### Management — Global bans and warnings

- `/gban USER_ID [reason]` — add the user to GARUDA's shared ban registry and attempt to ban them in every tracked group where the bot has permission.
- `/ungban USER_ID` — remove the registry entry and unban only groups where GARUDA itself applied the ban; pre-existing local admin bans are preserved.
- `/gbanlist` — show the latest 30 global-ban entries.
- `/warnings USER_ID` — show a user's warning count in this group.
- `/resetwarns USER_ID` — clear their warning count.

A GARUDA global ban is **not** a Telegram-wide ban. It applies only to groups where this bot is present and has the required admin permission. Groups are tracked when the bot joins or receives group messages.


## Interface layout

- Private `/start`: GARUDA dashboard with section buttons and back navigation; optional `START_IMAGE_URL` photo.
- `/ping`: online response with optional `PING_IMAGE_URL` photo.
- Private `/help`: detailed private help panel with dashboard navigation; optional `HELP_IMAGE_URL` photo.
- Group `/help`: compact group command panel; optional `HELP_IMAGE_URL` photo.
- If an image URL is missing or Telegram cannot fetch it, the command falls back to its text message.
- Group moderation, playback, alerts and ticket messages use short status-style replies; private chatbot/ticket conversations use their own DM presentation.


## Games plugin (Plugin 9)

The Games plugin is registered in the bot and stores game sessions in SQLite.

| Command | Game | Players |
|---|---|---:|
| `/chess` | Chess with legal move validation and check/checkmate detection | 2 |
| `/ludo` | Ludo with dice, four tokens per player, captures and exact finish | 2–4 |
| `/uno` | UNO with colour/number/action matching, Skip, Reverse, Draw Two and Wild cards | 2–6 |
| `/cards` | Blackjack against the dealer | 1 per hand |
| `/games` | Show the arcade menu | — |

Multiplayer games run in groups with Telegram inline buttons. UNO hands are delivered by private message; each player must start a private chat with GARUDA before asking to view their hand. Chess promotion currently auto-promotes to a queen. Ludo uses a simplified shared-track ruleset and is not advertised as a full tournament-grade implementation.

## SM Feed — official API integration (Plugin 5)

Only official platform APIs are used. No scraping, unofficial endpoints, browser cookies or account passwords are accepted.

Configure these Railway Variables before adding sources:

- `SMFEED_YOUTUBE_API_KEY`: Google Cloud project → enable YouTube Data API v3 → create an API key. GARUDA resolves a channel's uploads playlist and checks its newest videos.
- `SMFEED_INSTAGRAM_ACCESS_TOKEN`: Instagram API with Instagram Login token for an Instagram **Business or Creator** account. The integration reads that account's media through the official Graph API. Personal/consumer accounts are not supported. The token needs `instagram_business_basic`.
- `SMFEED_FACEBOOK_PAGE_ACCESS_TOKEN`: Page access token for a Page you manage. The Page Feed API requires `pages_read_engagement` and suitable Page access. A Page ID is used as the source.
- `META_GRAPH_API_VERSION`: optional; defaults to `v27.0`.

Group admin commands:

- `/smfeed add youtube UC_CHANNEL_ID`
- `/smfeed add instagram IG_USER_ID`
- `/smfeed add facebook PAGE_ID`
- `/smfeed remove PLATFORM ID`
- `/smfeed list`, `/smfeed on`, `/smfeed off`

GARUDA checks for new posts every 90 seconds and posts newly detected items only; adding a source records its latest item first, so it does not backfill old posts. Each platform credential is configured once per Railway service and can be used for multiple subscribed groups. The Instagram token must belong to the professional account whose numeric ID is added. The Facebook token must be authorized to read the Page whose ID is added. Meta may require app review/Advanced Access for use beyond app-role/test accounts; credentials and permissions must be approved by the platform owner. YouTube API quota limits apply.


## Join Request & Profile Safety

Enable the feature separately in each group with /joinsafety on. Use /joinsafety status to inspect its state and /joinsafety off to disable it. GARUDA must be a group administrator with the Invite Users permission, and the group must use join-request invite links.

The plugin declines requests with explicit adult terms in the profile name/username, blank names, or a small set of obvious machine-like name patterns. This is a conservative heuristic, not identity verification; unfamiliar names alone are not rejected. Optional vision screening can inspect the latest profile photo for clearly explicit content and visible human faces. To enable it, configure PROFILE_SAFETY_API_URL, PROFILE_SAFETY_API_KEY, and PROFILE_SAFETY_MODEL with a vision-capable OpenAI-compatible provider. Images are sent to that provider, so review its privacy and retention terms. Without these variables, only text checks run.

When a visible human face is detected with sufficient confidence, GARUDA sends a privacy advisory using Telegram's temporary `user_chat_id` while the join request is still pending, then approves the request. Telegram only guarantees this temporary address until the request is processed, so the notice must be sent immediately before approval; the user is not rejected for having a face photo. Face detection cannot determine whether a photo is an original camera photo, stolen, or AI-generated. The warning is precautionary, not an accusation. If the vision service is unavailable or returns an error, the plugin does not reject a request based on the image alone. The plugin cannot reliably determine a person's actual age from a profile name, username, or photo; it screens explicit adult terms and clearly explicit imagery instead.


## Complaint & Application Management (Plugin 15)

This plugin is separate from the general Help Desk ticket system. GARUDA interviews the applicant, generates a PDF application, returns it for review, and sends it to the configured support group only after the applicant explicitly confirms.

1. The bot owner configures the support group once with `/ticketsetup` in that group. This is shared with the Help Desk; only the configured `BOT_OWNER_ID` can set it.
2. The applicant opens GARUDA in private chat and sends `/complaint`.
3. The applicant chooses **Anonymous Report** or **Normal Report**. Normal reports ask for name, contact details, and address; anonymous reports do not request these identifying details and instead ask for a non-identifying incident location.
4. The applicant may send up to three evidence screenshots as Telegram photos, then uses `/previewcomplaint`.
5. GARUDA generates a PDF and sends it to the applicant. The applicant reviews it and presses **Verify & Submit**. The **Edit / Restart answers** button allows corrections before submission.
6. Only after confirmation does GARUDA copy the PDF and evidence to the configured support group and post a case card with **Accept**, **Reject**, and **Record action** buttons.
7. Only administrators of that configured support group can use the buttons or `/caseaction CASE_ID action details`.
8. Applicants receive the decision/action in private chat and can check their cases with `/mycomplaints`. Drafts can be discarded with `/cancelcomplaint`.

Commands:
- `/complaint`
- `/previewcomplaint`
- `/editcomplaint`
- `/cancelcomplaint`
- `/mycomplaints`
- Support group admin: `/caseaction CASE_ID action details`

**Privacy:** anonymous reports hide the applicant's name and Telegram ID from the support-group case card and omit personal identity questions from the PDF. The bot still retains the Telegram ID internally to deliver the PDF and status updates, so this is anonymity from support-group reviewers, not from the bot/operator or Telegram. Evidence may reveal identity; applicants should redact faces, usernames, phone numbers, and other identifying details. Applicant answers, generated PDFs, and evidence are sent only to the configured support group, not publicly to the Support Channel. The bot must be able to send messages and copy messages into the support group. The support channel link is shown in the applicant's confirmation when `SUPPORT_CHANNEL_URL` is configured.

## Bot Lifecycle Monitor

Set `SUPPORT_GROUP_ID` to the numeric ID of the private Telegram support group. After GARUDA completes startup, it posts a best-effort **BOT ONLINE** report with the SQLite connectivity check, plugin-loading status, registered router count, process uptime, UTC start time, and Railway build/deployment identifier when available.

An owner-triggered `/restart` posts a **RESTARTING** notice before calling Railway. A Railway dashboard/manual redeploy does not have a guaranteed pre-shutdown notice; GARUDA reports online again after the new process starts. Lifecycle alerts are informational and do not replace Railway health checks or runtime logs.
