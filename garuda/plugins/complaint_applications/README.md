# Complaint & Application Management

The bot interviews the applicant, creates a PDF application, returns it for review, and submits it only after the applicant confirms.

## Setup

1. Add GARUDA to the designated private support group and allow it to send messages and copy messages.
2. Set `BOT_OWNER_ID` in Railway Variables.
3. As the bot owner and a group administrator, send `/ticketsetup` once in the support group. This setting is shared with the Help Desk plugin.
4. Set `SUPPORT_CHANNEL_URL` if applicants should see a Support Channel link after submission.

No extra API key or Railway variable is required. The plugin uses the existing SQLite database. The PDF generator uses ReportLab.

## Applicant flow (private DM)

- `/complaint` — start an interview; the bot asks eight questions one at a time.
- Answer each question in a separate message. The application collects name, contact, address, subject, incident date, description, requested action, and declaration.
- Send up to three evidence screenshots as Telegram photos after answering all questions.
- `/previewcomplaint` — generate the PDF and receive it in DM with **Verify & Submit** and **Edit / Restart answers** buttons.
- The application is copied to the support group only after the applicant presses **Verify & Submit**.
- `/editcomplaint` — restart the answers while keeping evidence images.
- `/cancelcomplaint` — delete the current draft.
- `/mycomplaints` — view the latest ten submitted cases and status.

The applicant must start GARUDA in private chat to receive the PDF and status updates. The PDF is generated from the applicant's answers. Review the returned PDF carefully before confirming. Unicode font rendering depends on fonts installed in the Railway runtime; the generator uses an installed Noto Malayalam or DejaVu font when available.

## Support-group actions

- Case cards include Accept, Reject, and Record action buttons.
- Only Telegram administrators of the configured support group can use the buttons.
- `/caseaction CASE_ID action details` records an action and notifies the applicant.

## Limits and privacy

- Each answer is limited to 5,000 characters.
- Up to three evidence screenshots.
- Attachments are copied only to the configured private support group, not published in the Support Channel.
- Applicant responses and Telegram source-message references are stored in SQLite.
- Users should provide only information and evidence they are authorized to share.
