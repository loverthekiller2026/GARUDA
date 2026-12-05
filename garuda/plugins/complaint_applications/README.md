# Complaint & Application Management

The bot interviews the applicant, creates a PDF application, returns it for review, and submits it only after the applicant confirms.

## Setup

1. Add GARUDA to the designated private support group and allow it to send messages and copy messages.
2. Set `BOT_OWNER_ID` in Railway Variables.
3. As the bot owner and a group administrator, send `/ticketsetup` once in the support group. This setting is shared with the Help Desk plugin.
4. Set `SUPPORT_CHANNEL_URL` if applicants should see a Support Channel link after submission.

No extra API key or Railway variable is required. The plugin uses the existing SQLite database. The PDF generator uses ReportLab.

## Applicant flow (private DM)

- `/complaint` — choose **Anonymous Report** or **Normal Report** before the interview.
- Normal reports ask eight questions and include the applicant name, contact details, and address in the PDF.
- Anonymous reports ask six questions and do not request name, phone/email, or personal address. The PDF and support-group case card are labelled anonymous and do not display the applicant Telegram ID or name.
- Send up to three evidence screenshots as Telegram photos after answering all questions. For anonymous reports, hide faces, usernames, phone numbers, account handles, and other identifying details in screenshots before sending.
- `/previewcomplaint` — generate the PDF and receive it in DM with **Verify & Submit** and **Edit / Restart answers** buttons.
- The application is copied to the support group only after the applicant presses **Verify & Submit**.
- `/editcomplaint` — restart the answers while keeping evidence images.
- `/cancelcomplaint` — delete the current draft.
- `/mycomplaints` — view the latest ten submitted cases and status.

The applicant must start GARUDA in private chat to receive the PDF and status updates. The PDF is generated from the applicant's answers. Review the returned PDF carefully before confirming. In anonymous mode, the bot still stores the applicant's Telegram user ID internally so it can send the PDF, decisions, and status updates. This means anonymity is from the support-group reviewers, not from the bot/operator or Telegram. Do not promise absolute anonymity; identifying details voluntarily included in the report or evidence can still reveal the applicant. Unicode font rendering depends on fonts installed in the Railway runtime; the generator uses an installed Noto Malayalam or DejaVu font when available.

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
