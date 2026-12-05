# Group Security

This plugin adds three per-group protections. It is disabled by default and is enabled by a group admin or an authorized GARUDA moderation user.

## Commands

- `/security on` — enable Anti-Flood, Anti-Raid and CAPTCHA.
- `/security off` — disable all three protections.
- `/security status` — show current settings.
- `/security flood on|off` — control message-rate protection.
- `/security raid on|off` — control join-spike detection and temporary lockdown.
- `/security captcha on|off` — control new-member verification.

## Default thresholds

- **Anti-Flood:** seven messages by one non-privileged member within eight seconds. GARUDA attempts to delete the triggering message and restricts that member for 30 seconds.
- **Anti-Raid:** eight member joins within ten seconds. GARUDA temporarily disables ordinary group messaging for five minutes, then restores the group's permissions captured before lockdown. A repeated raid during an active lockdown extends its timer without overwriting the original permissions.
- **CAPTCHA:** new non-bot members are temporarily restricted and receive a simple arithmetic challenge. They have two minutes and up to three attempts. A correct answer restores the group's current default permissions for that member; timeout or three wrong answers causes GARUDA to remove the member (ban then unban, so they may request/join again).

## Telegram requirements

Make GARUDA an administrator and grant:
- Delete messages (Anti-Flood)
- Restrict members (Anti-Flood and CAPTCHA)
- Manage chat permissions (Anti-Raid lockdown)
- Receive `chat_member` updates (Telegram sends these when the bot is an administrator)

If a required permission is missing, the affected action is logged and may not be applied. Test in a private group before enabling in a large production group.

## Safety and operational notes

- Thresholds are conservative fixed defaults in this release; per-group custom threshold commands are not included yet.
- Admins, GARUDA Power Users and dynamic SUDO users are exempt from Anti-Flood.
- CAPTCHA and Anti-Raid are group-wide; enabling CAPTCHA can add friction for every new member.
- Anti-Raid lockdown temporarily changes the group's default permissions. GARUDA stores the previous permissions in SQLite and restores them after the timer. Keep the Railway volume mounted so this state survives a restart.
- A bot restart during an active lockdown is handled by the background recovery worker after startup. If GARUDA is removed or loses admin rights before restoration, an administrator may need to restore the group's permissions manually.
- This is automated mitigation, not a guarantee against all raids or coordinated spam. Keep human admins available.
