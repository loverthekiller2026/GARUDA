# Complaint & Application Management

This plugin handles formal applications separately from ordinary Help Desk tickets.

## Setup

1. Add GARUDA to the designated support group and allow it to send messages and copy messages.
2. Set `BOT_OWNER_ID` in Railway Variables.
3. As the bot owner and a group administrator, send `/ticketsetup` once in the support group. The setting is shared with the Help Desk plugin.
4. Set `SUPPORT_CHANNEL_URL` if applicants should see a Support Channel link after submission.

No additional API key or Railway variable is required. The plugin uses the existing SQLite database and creates its tables automatically during normal database initialization.

## Applicant commands (private DM)

- `/complaint [subject]` — create a draft.
- Send one PDF application (maximum 10 MB).
- Send up to three evidence screenshots as Telegram photos.
- `/submitcomplaint` — submit the PDF and evidence to the configured support group.
- `/cancelcomplaint` — delete the current draft.
- `/mycomplaints` — view the latest ten submitted cases and their status.

A user must start GARUDA in private chat before the bot can send application status updates.

## Support-group commands and actions

- Case cards include Accept, Reject, and Record action buttons.
- Only Telegram administrators of the configured support group can use the buttons.
- `/caseaction CASE_ID action details` records an action and notifies the applicant.

The support group must be the one configured by the bot owner with `/ticketsetup`. Group members who are not administrators cannot decide cases.

## Limits and privacy

- Exactly one PDF per case; maximum 10 MB.
- Up to three evidence screenshots.
- Attachments are copied only to the configured private support group, not published in the Support Channel.
- The bot stores source message references and case metadata in SQLite; the original uploaded media remains in the applicant's Telegram chat.
- Users should submit only documents and evidence they are authorized to share.
