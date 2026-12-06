# Gemini Live reminder demo

## Run the two-case live check (macOS)

1. Verify access to the credits-backed Vertex AI project and application-default login.
2. From this folder, with the app's Python and frontend dependencies installed and macOS's **Lekha** Hindi voice available, run:

   ```sh
   .venv/bin/python scripts/demo_voice.py --project YOUR_PROJECT_ID --out /tmp/merchant-voice-run --run-live
   ```

This makes up to **two billable Vertex AI turns**. The output directory must not already exist. The harness starts its own loopback app and short-lived, isolated PostgreSQL fixture; it does not restart your demo, change your catalogue, or send a real reminder. It submits the same synthesized Hindi utterance in quiet and with synthetic competing chatter mixed at +8 dB speech-to-noise:

> राहुल शर्मा के लिए, नहीं, राहुल वर्मा के लिए बकाया रकम का रिमाइंडर तैयार करो।

A pass needs exactly one draft for **Rahul Verma, ₹850**, actual Gemini reply audio, and a **simulated** receipt after explicit approval. For each run, `results.json` records actual draft, transcripts, audio bytes, timestamps and usage metadata. When reply audio is available, the conversation WAV pairs the transmitted sample and the actual Gemini reply, with the measured client wait between them.

The script measures end of streamed speech → first returned PCM at the WebSocket client. It does **not** measure browser silence detection, microphone capture, device playback, or live shop acoustics. The browser is the right place to measure the last voiced frame → scheduled playback and record a submission video.

## Record the reviewer-facing browser demo

1. Open the voice workspace on the running demo and share the app window with audio capture. Use only the seeded PostgreSQL data.
2. Tap the mic and say the corrected reminder request above without ending the turn after “राहुल शर्मा”. Show that only Rahul Verma appears, his saved balance is ₹850, and nothing is sent.
3. Show actual Gemini Hindi audio and the session's measured latency and estimated model cost; leave those fields unclaimed if the app receives no audio or usage. Never label an unmeasured run sub-second.
4. Approve on screen and show the receipt is simulation-only. Repeat with nonprivate background chatter to demonstrate noise handling. Keep a noisy run distinct from a quiet run; one successful test is not a general noise-resilience benchmark.
