# Email Cleanup Agent — Setup

This repository includes a safety-first Gmail cleanup agent that runs in GitHub Actions. The weekly schedule always uses **dry-run** mode: it scans the inbox, writes a Markdown report, and changes nothing.

Permanent deletion is not implemented. Apply mode can only archive, label, or move matching mail to Trash.

## GitHub Actions Secrets

Add these repository secrets under **Settings → Secrets and variables → Actions**:

| Secret | Required | Purpose |
| --- | --- | --- |
| `GMAIL_CLIENT_ID` | Yes* | Google OAuth client ID |
| `GMAIL_CLIENT_SECRET` | Yes* | Google OAuth client secret |
| `GMAIL_REFRESH_TOKEN` | Yes* | Offline refresh token for the mailbox to scan |

\* Existing Revvel names also work as fallbacks: `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and `GOOGLE_REFRESH_TOKEN`. Prefer the `GMAIL_*` names for this workflow.

The OAuth client must have the Gmail API enabled and a refresh token with at least:

- `https://www.googleapis.com/auth/gmail.modify`

Never commit client secrets, refresh tokens, or `.env` files.

## Obtain a refresh token

1. In [Google Cloud Console](https://console.cloud.google.com/), enable the Gmail API.
2. Create an OAuth 2.0 client. A Desktop app client is the simplest option for a one-time token grant.
3. Complete the OAuth consent flow with `access_type=offline` and `prompt=consent`.
4. Exchange the authorization code for tokens and copy the `refresh_token` value into `GMAIL_REFRESH_TOKEN`.

The Revvel app already uses `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` for interactive Gmail login. The scheduled job additionally needs a refresh token because it runs unattended.

## Configure cleanup rules

Edit [`config/cleanup_rules.yaml`](./config/cleanup_rules.yaml):

- `allowlist_senders` — never cleaned up
- `blocklist_senders` — cleanup candidates when they pass safety checks
- `thresholds.high_volume_min_messages` — sender volume that qualifies as high-volume
- `thresholds.old_unread_marketing_days` — age for unread promotional mail
- `apply.default_action` — `archive`, `label`, or `trash`

Safety exclusions always apply, regardless of config: bills, invoices, receipts, travel confirmations, e-tickets, banking/financial notices, medical/legal mail, security/2FA/account notices, and starred or important messages.

## Trigger the first dry-run

1. Confirm the three Gmail secrets are set.
2. Open **Actions → Email Cleanup → Run workflow**.
3. Leave **dry_run** checked (`true`).
4. Open the completed run and read:
   - the job summary
   - the `email-cleanup-report` artifact

The scheduled job runs every Monday at 09:00 UTC in dry-run mode.

## Apply cleanup (optional)

Only after reviewing a dry-run report:

1. Run **Email Cleanup** again.
2. Uncheck **dry_run**.
3. The agent applies the configured non-destructive action to messages that match the rules **and** pass every safety exclusion.

## Local dry-run

```bash
python3 -m pip install -r requirements-cleanup.txt
export GMAIL_CLIENT_ID="..."
export GMAIL_CLIENT_SECRET="..."
export GMAIL_REFRESH_TOKEN="..."
export DRY_RUN=true
python3 -m email_cleanup --report email-cleanup-report.md
```

## Tests

```bash
python3 -m pip install -r requirements-cleanup.txt
python3 -m pytest -q
```
