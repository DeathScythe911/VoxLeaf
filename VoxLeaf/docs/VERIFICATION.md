# Verification and remaining limits

## Passed in this environment

- Python 3.12 Linux, real Uvicorn HTTP requests, downloaded real models.
- Kokoro: 54 voices listed; af_heart real synthesis from EPUB, DOCX and PDF text.
- MP3 encoding at 64 kbit/s, FFmpeg decode validation, cache reuse.
- Real Whisper base CPU int8 transcribed Kokoro-generated narration correctly.
  This is an integration test of speech decoding, not a real microphone/noise test.
- Two-user isolation on book and audio endpoints.
- Whole-book generation for a two-chapter EPUB.
- Queued preparation restarted with a new backend process; cancellation; progress
  and manual bookmark timestamps, saved voice and settings survived restart and
  logout/login. Tested exact API timestamps, not perceived browser playback.
- Unit/integration regression suite: see test-results.txt. Covers all original
  tests plus progress conflicts, quota enforcement, actual MP3 encoding,
  cancelled-job races, safe malformed input, document tables, hostile XML,
  restart recovery, paid API opt-in and cross-site mutation rejection.
- JavaScript syntax and Python compilation.
- Dependency advisory scan: dependency-audit.json. No known advisories in the
  resolved dependency set after updating cryptography and PyMuPDF. This is not proof that
  every bundled native library is vulnerability-free.

Commands:

```sh
python -m pip install -r requirements-dev.txt -r requirements-local-ai.txt
python -m pytest -q
node --check static/app.js
python -m compileall -q voxleaf scripts
python scripts/download-local-models.py
python scripts/verify-real-ai.py
python -m pip_audit -r requirements.txt -r requirements-local-ai.txt
```

Real HTTP test output is in real-ai-results.json. Timing depends on this host;
it is not a VPS throughput promise. A 300-chapter synthetic short book was used
for interruption/cancellation; a full-length novel was NOT completely rendered.
The real test does not use mocked synthesis or transcription.

## Unverified / required before sharing

- Desktop visual/browser flow and mobile responsive layouts. Cloud Browser's
  localhost points at a different service, returning an invalid-bearer response;
  it could not reach this workspace's app. No browser success is claimed.
- Android Chrome, iPhone Safari, actual microphone permission/recording, Bluetooth,
  lock-screen/background playback, close/reopen and exact audible bookmark seek.
- Audible transition duration. Existing audio elements now prefetch actual next
  chapter data and valid passages, and avoid waiting for progress writes before
  starting the next clip. This is buffered playback, NOT sample-accurate gapless
  playback; MP3 padding and browser scheduling can leave gaps. A cold cache on a
  slow/contended server can still buffer. Whole-book preparation avoids inference
  waits once complete.
- Docker build, Compose startup, TLS certificate issuance, public networking and
  restore drill on a provisioned server: no Docker executable/server access here.
- Windows PowerShell execution: no Windows or pwsh runtime available. Scripts
  were corrected and reviewed but have not been executed on Windows.
- Production concurrency/peak RAM, full novel generation, model/language edge
  cases, translated books, scanned-PDF OCR and optional Google APIs.
- Automated nightly backup scheduling and offsite storage require server access.

A stale client receives HTTP 409 and must reopen the book to adopt the newest
position; it cannot silently overwrite it. The UI stops saving on a write error
and asks to reopen, so transient network errors need that recovery too. Page-close
beacons are best-effort and can race in-flight saves; the revision guard prevents
stale overwrite, but the last few seconds can be lost if a browser kills the tab
without sending events. Five-second autosave limits normal exposure. Legacy API
clients omitting revision retain compatibility and do not get conflict protection.
Browser device voices cannot resume within a spoken passage; exact time restore
requires generated Kokoro/Cloud audio. New manual bookmarks also snapshot narrator, language, speed and pitch; older
bookmarks without those fields retain the current book preferences.

## Manual public acceptance checklist

1. Open real HTTPS hostname on desktop and phone; register two different users.
2. Upload representative EPUB/PDF/DOCX; verify reading order, chapters and tables.
3. Select af_heart, play, prepare whole book and inspect progress/errors/cancel.
4. Listen across chapter boundaries; confirm next audio is cached and measure gaps.
5. Seek to mid-passage, pause, bookmark, close tab, reopen and compare position.
6. Sign in on second device; verify resume and named bookmark selection/deletion.
7. Leave an older tab open and save from it: verify conflict is clearly reported.
8. Try another user's book/audio/bookmark/job URLs: require 404 and no data.
9. Test Whisper using real mic in Safari/Chrome over HTTPS. Google stays disabled.
10. Restart container during preparation; verify cache reuse and queue recovery.
11. Perform backup/restore to a separate volume and recheck logins/books/audio.

Do not describe the full definition of done as satisfied until these checks and
the public deployment have passed.
