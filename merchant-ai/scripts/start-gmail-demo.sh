#!/bin/bash
set +x
set -euo pipefail
if [[ $# -ne 3 || ! "$1" =~ ^[A-Za-z0-9._+%-]+@gmail\.com$ || ! "$2" =~ ^[A-Za-z0-9._+%-]+@gmail\.com$ || -z "$3" ]]; then
  echo 'Usage: bash scripts/start-gmail-demo.sh SENDER_GMAIL DEMO_INBOX_GMAIL "Demo customer name"' >&2
  exit 2
fi
if [[ ! -t 0 ]]; then
  echo 'Run this in your own Mac Terminal; the credential prompt must be private.' >&2
  exit 2
fi
cd -- "$(dirname -- "$0")/.."
: "${GOOGLE_CLOUD_PROJECT:?Set the project ID for your own demo}"
export GOOGLE_CLOUD_PROJECT
export MERCHANT_DEMO_PORT="${MERCHANT_DEMO_PORT:-8092}"
if lsof -nP -iTCP:"$MERCHANT_DEMO_PORT" -sTCP:LISTEN 2>/dev/null | grep -q LISTEN; then
  echo "Port $MERCHANT_DEMO_PORT is already in use." >&2
  exit 2
fi
export MERCHANT_EMAIL_ENABLED=1 MERCHANT_EMAIL_ROUTE_FIXTURES=1 MERCHANT_EMAIL_FIXTURE_NAME="$3"
export MERCHANT_SMTP_HOST=smtp.gmail.com MERCHANT_SMTP_PORT=587 MERCHANT_SMTP_TLS=starttls
export MERCHANT_SMTP_USER="$1" MERCHANT_SMTP_FROM="$1" MERCHANT_SMTP_DEMO_INBOX="$2"
printf 'Gmail App Password for %s (input hidden): ' "$1" >&2
IFS= read -r -s app_password
printf '\n' >&2
app_password="${app_password// /}"
if [[ ! "$app_password" =~ ^[[:alpha:]]{16}$ ]]; then
  echo 'Enter the 16-character Google App Password, not your normal account password.' >&2
  exit 2
fi
export MERCHANT_SMTP_PASSWORD="$app_password"
unset app_password
# Verify authentication without submitting a message.
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python - <<'PYAUTH'
import smtplib, ssl, sys
from reminder_email import MailConfig
config=MailConfig.from_env()
if not config:
    sys.exit("Email settings are not valid.")
try:
    with smtplib.SMTP(config.host,config.port,timeout=9) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        smtp.login(config.username,config.password)
except smtplib.SMTPAuthenticationError:
    sys.exit("Gmail rejected the App Password. Check that it was created for the sender account.")
except (OSError,smtplib.SMTPException):
    sys.exit("Could not verify Gmail SMTP. No email was sent.")
print("Gmail authentication verified. No email sent.")
PYAUTH
printf 'Opening local demo at http://127.0.0.1:%s/ (leave this Terminal running)\n' "$MERCHANT_DEMO_PORT"
exec env PYTHONDONTWRITEBYTECODE=1 node frontend/test-db.mjs --demo
