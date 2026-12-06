#!/usr/bin/env bash
# Read-only. Does not enable services, link billing, provision resources or invoke Gemini.
set -euo pipefail
base="$(cd "$(dirname "$0")" && pwd)"
sdk="${GCLOUD_BIN:-gcloud}"
if ! command -v "$sdk" >/dev/null 2>&1 && [ -x "$base/../.local-tools/google-cloud-sdk/bin/gcloud" ]; then
  sdk="$base/../.local-tools/google-cloud-sdk/bin/gcloud"
fi
command -v "$sdk" >/dev/null 2>&1 || { echo "Install the Google Cloud CLI." >&2; exit 2; }
export CLOUDSDK_CORE_DISABLE_PROMPTS=1
active="$("$sdk" auth list --filter='status:ACTIVE' --format='value(account)' --quiet)"
[ -n "$active" ] || { echo "No active Google Cloud CLI sign-in. Run gcloud auth login first." >&2; exit 2; }
project="${1:-${GOOGLE_CLOUD_PROJECT:-}}"
[ -n "$project" ] || { echo "Specify the approved hackathon project ID explicitly." >&2; exit 2; }
[[ "$project" =~ ^[a-z][a-z0-9-]{4,28}[a-z0-9]$ ]] || { echo "Use an explicit Google Cloud project ID, not a name or number." >&2; exit 2; }
state="$("$sdk" projects describe "$project" --format='value(lifecycleState)' --quiet)"
[ "$state" = ACTIVE ] || { echo "The project is not active." >&2; exit 3; }
billing="$("$sdk" billing projects describe "$project" --format='value(billingEnabled)' --quiet)"
case "$billing" in
  True|true) printf 'Project: %s; billing linked and enabled.\n' "$project" ;;
  *) echo "Billing is not enabled. No deployment action was taken." >&2; exit 3 ;;
esac
enabled="$("$sdk" services list --enabled --project="$project" --format='value(config.name)' --quiet)"
for service in aiplatform run cloudbuild artifactregistry sqladmin secretmanager; do
  name="${service}.googleapis.com"
  if grep -Fqx "$name" <<< "$enabled"; then
    printf 'Enabled:     %s\n' "$name"
  else
    printf 'Not enabled: %s\n' "$name"
  fi
done
echo "In Billing → Credits, confirm this account holds the hackathon credit and check coverage and expiry before incurring usage."
