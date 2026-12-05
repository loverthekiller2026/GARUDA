# Join Request & Profile Safety

This plugin is opt-in per group. A group admin enables it with `/joinsafety on` and can inspect or disable it with `/joinsafety status` / `/joinsafety off`.

## Join-request checks

- Rejects a missing/blank name and a small set of obvious machine-like name patterns. It does not verify legal identity and does not reject a person merely because their name is unfamiliar.
- Rejects explicit adult/sexual terms found in the profile name or username. Matching is case-insensitive and supports Unicode text, including the configured Malayalam term.
- If optional vision moderation is configured, checks the latest profile photo for clearly explicit sexual content. An image-only rejection requires a high confidence threshold; service errors do not reject the request.
- Approves requests that pass the configured checks.
- If a high-confidence visible human face is detected, GARUDA attempts to send a privacy advisory to Telegram's temporary `user_chat_id` immediately **before** approving the request. Telegram guarantees that temporary address only while the join request is pending, so delivery is best-effort and must happen before approval.
- The advisory is a precaution only. Face detection cannot establish whether a photo is an original camera photo, copied/stolen, or AI-generated. It does not identify the person, determine their age, or automatically remove their photo.

## Required Telegram permissions

Add GARUDA as a group administrator and grant **Invite Users** so it can approve or decline join requests. The group must use join-request invite links; ordinary direct joins do not trigger this plugin.

## Optional vision API variables

Set all three variables to enable profile-image screening:

- `PROFILE_SAFETY_API_URL`: OpenAI-compatible chat-completions endpoint.
- `PROFILE_SAFETY_API_KEY`: provider API key; keep it private in Railway Variables.
- `PROFILE_SAFETY_MODEL`: a vision-capable model that accepts image URLs/data URLs.

Without these variables, the plugin still checks profile names and usernames, but does not inspect profile-photo content. Images are sent to the configured provider for analysis; review that provider's data-retention/privacy terms before enabling it.

## Commands

- `/joinsafety on`
- `/joinsafety off`
- `/joinsafety status`
