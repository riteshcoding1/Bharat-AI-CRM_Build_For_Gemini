# Merchant AI · Gemini edition

A separate extension of the Scaler/Wispr submission, based on bca2b4e. The submitted Hatchable app and data are unchanged. This prototype covers a multi-item credit-slip-to-reminder workflow using fictional records.

## Why this stack

- **React + TypeScript + Vite** matches the original repo's frontend stack. Components separate the voice, approval and evidence views; TypeScript checks browser events and draft data. The compiled UI ships with the backend.
- **FastAPI + Gemini Live** streams audio over one WebSocket. Google credentials stay on the server. Gemini interprets Hindi/Hinglish, corrections and follow-ups, but cannot approve or post transactions.
- **PostgreSQL locally and Cloud SQL on Google Cloud** use the same relational patterns as the original CRM. Currency is stored in integer paise. Customer-level transaction locking and a unique slip ID guard stale or duplicate approvals. Cloud Run instances do not own the ledger.

This custom voice app uses Google Cloud's Gemini Enterprise Agent Platform Live API. It is not an agent registered inside the separate Gemini Enterprise workspace app. Verify the organizer's exact requirement before claiming the latter. Reminder delivery is simulated on the public reviewer instance. A private installation can explicitly enable allowlisted email as described below.

## Run and test locally

    cd merchant-ai
    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    npm --prefix frontend ci
    npm --prefix frontend run build
    node frontend/test-db.mjs
    node --test frontend/test-mic.mjs frontend/test-greeting.mjs frontend/test-sublines.mjs frontend/test-turn-audio.mjs frontend/test-voice-cost.mjs
    node frontend/test-db.mjs --demo

Optional: add a display name with `VITE_SHOPKEEPER_NAME` in `frontend/.env.local` before building. Without a name, the greeting remains generic.

Open http://127.0.0.1:8080 for the demo. The runner starts a private, temporary local PostgreSQL instance. Records survive browser refresh while it is running and are discarded when you stop it. For persistence across process restarts, set MERCHANT_DATABASE_URL to a dedicated PostgreSQL database and run the FastAPI server directly.

For real voice calls, set GOOGLE_CLOUD_PROJECT and authenticate with Google Cloud Application Default Credentials (gcloud auth application-default login). An ordinary gcloud auth login is for deployment and does not by itself set local application credentials. Without this, the UI refuses to pretend Gemini is connected. The tests exercise seeded lookups, corrections, ambiguity, invalid quantities, concurrency, expiry, duplicate approvals, a mocked Gemini WebSocket, and HTTP assets. The microphone worklet also has synthetic pause-detection tests. Neither suite measures live speech accuracy or latency.

## Private Cloud Run deployment

First sign in with the account that redeemed the hackathon credit. Run `./cloud-preflight.sh your-project` for a read-only check of the project, billing linkage, and enabled APIs. Linked billing does not prove credits apply: compare the linked account with **Billing → Credits**, check remaining credit, expiry and eligible services/SKUs, then check the first small Vertex Live test in Billing Reports before a larger deployment. Do not buy an AI Studio prepaid balance for this backend.

An alerts-only budget doesn't stop charges. If available, use a separate project-scoped spend cap for each eligible service (Agent Platform and Cloud Run); caps use estimated gross spend and can overshoot. Cloud SQL and other persistent resources can still incur charges; confirm their costs and set a cleanup date before they exceed the credit or it expires. Don't deploy unless these checks are satisfactory.

Use the approved hackathon project and an existing Cloud SQL PostgreSQL instance. Enable Cloud Run, Cloud Build, Artifact Registry, Cloud SQL Admin, Secret Manager and Vertex AI. The service account needs Cloud SQL Client, Vertex AI User and access to the single DSN secret. The PostgreSQL DSN should point to the Cloud SQL Unix socket at /cloudsql/PROJECT:REGION:INSTANCE. Cloud SQL may incur charges even when Cloud Run is idle.

    export PATH="$PWD/../.local-tools/google-cloud-sdk/bin:$PATH"  # optional checkout-local CLI
    gcloud auth login
    export GOOGLE_CLOUD_PROJECT=your-project
    export MERCHANT_RUNTIME_SA=merchant-runtime@your-project.iam.gserviceaccount.com
    export MERCHANT_CLOUD_SQL_INSTANCE=your-project:us-central1:your-instance
    export MERCHANT_DB_SECRET=merchant-postgres-dsn
    ./deploy.sh

The script keeps Cloud Run private. The default model is Gemini 3.8 Live in us-central1. Test through an authenticated Cloud Run proxy. Don't grant access or make the service public without establishing reviewer access and cloud budget constraints.

## Demo script

1. Press the mic and say “Rahul Sharma ke naam do kilo cheeni aur do litre tel udhaar likho.” Pause or press again. The assistant should read back the items and verified total and ask for on-screen approval once, and the slip should show two lines totaling ₹396; nothing is saved.
2. Start another turn: “Nahi, cheeni teen kilo kar do.” Only the sugar row changes. The assistant reads the revised list and total. Review ₹444 and the balance preview (₹1,250 → ₹1,694), then approve once. Ask for the saved balance and listen to the amount, or draft a reminder.
3. Try “do kilo tel” to see a unit clarification, or just “Rahul” to see a customer clarification. Show actual observed latency and the Cloud Run revision only if verified.
4. Keep the video between one and two minutes and test reviewer links in a signed-out browser.

See TEST-CASES.md for the manual live-voice matrix. Guide text, automated fixture results and real live-voice measurements are not interchangeable.

[Gemini Live](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/live-api) · [Cloud Run and Cloud SQL](https://docs.cloud.google.com/sql/docs/postgres/connect-run)

## Dynamic records

Customers have stable PostgreSQL IDs; normalized phone/email are unique for this demo and names may repeat. The catalogue separates loose items from packed SKUs. A slip groups its lines; each line stores quantity, confirmed unit price and amount. A single transaction saves the slip, increases the balance and deducts all affected stock. An edit changes the approval token, and an unresolved edit disables approval. Customers and Stock are separate screens for adding records.

### Judge verification

- The **Ledger** tab reconciles opening balance + posted credit sales − received payments. It checks the running balance of posted entries and can compare against a separately entered closing balance. Recording a payment logs money already received; it does not transfer funds or sync with a bank.
- Add `?debug=1` to the local URL and open **Session diagnostics**. The server metric starts when it receives the turn-end marker. The browser metric estimates last voiced frame to playback and includes pause detection; noise can affect that estimate. The automatic pause is 1.6 s. Tap again instead of waiting to measure manual finish. These are distinct measurements, not a sub-second claim.
- For a fresh session's first reminder, a model-cost estimate is shown only when usage includes the audio response and all applicable modality counts. It uses published Gemini 3.8 Live prices and excludes infrastructure, messaging, credits and taxes. It is not a billing statement.
- To preserve an existing local demo, run a second isolated sample database with `MERCHANT_DEMO_PORT=8081 GOOGLE_CLOUD_PROJECT=your-project node frontend/test-db.mjs --demo`. Restarting either sample instance resets only its temporary data.

### Demo stock and brands

The local `node frontend/test-db.mjs --demo` launcher loads 54 fictional stock rows into its temporary PostgreSQL database: everyday staples, loose generics, and clearly labelled branded packages. To load the expanded seed on an explicitly designated prototype database, set `MERCHANT_DEMO_STOCK=1` before starting the backend. The added rows are defined in `demo_catalogue.py`. Start with an isolated database for reviewers; prices and opening quantities are illustrative. Seeding does not overwrite existing SKUs.

Use **Stock → Add item** to create additional rows without restarting. Enter a brand when known, or leave it blank to record **Generic**. Use brand-qualified aliases for branded items. Voice requests without a brand should select Generic; named brands never substitute for generic stock. A missing entry produces a spoken prototype availability message and does not create an approvable slip.

### Cash sales and existing khata payments

“2 किलो चावल, नकद दे दिया” prepares a cash bill. Approving it writes an itemized cash receipt and deducts stock atomically without changing a customer balance. Open **Print receipt** on the saved bill to choose a printer or save as PDF; no receipt is printed automatically. This only records cash already received.

“राहुल शर्मा के ₹1,200 आ गए” instead prepares a payment against Rahul's existing khata. Review the customer, amount, and old/new balances and use **Record received payment**. If no payment method is supplied it remains unspecified. This neither transfers money nor creates a sale.

### Optional reviewed reminder email

Reminders default to simulation. For a private app or local demo, explicitly enable SMTP using server-side secrets only:

- `MERCHANT_EMAIL_ENABLED=1`
- `MERCHANT_SMTP_HOST`, `MERCHANT_SMTP_USER`, `MERCHANT_SMTP_PASSWORD`, `MERCHANT_SMTP_FROM`
- `MERCHANT_SMTP_DEMO_INBOX`: the single real inbox you own or are authorized to use.
- `MERCHANT_SMTP_TLS=starttls` (default port 587) or `ssl` (default port 465); override with `MERCHANT_SMTP_PORT`.
- `MERCHANT_EMAIL_ROUTE_FIXTURES=1`: optional; explicitly route fictional `example.test` customer reminders to that demo inbox, clearly labeled in the preview. Otherwise the customer's ledger address must match the allowlisted inbox.

Restart the backend after configuring. Review the exact recipient, subject, and message and click **Send email**. Gemini cannot send email, and voice approval never sends reminders. The server rechecks the balance and recipient, limits attempts, and does not automatically retry an uncertain send. An SMTP acceptance is not evidence of inbox arrival. Keep email disabled on unauthenticated public previews and do not commit credentials.
