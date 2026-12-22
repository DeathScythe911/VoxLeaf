# VoxLeaf Desktop

For local Windows and Linux installation, start with [START-DESKTOP.txt](START-DESKTOP.txt).
The original server deployment documentation follows.

# Updated engineering release — 18 November 2026

Start with [deployment and recovery](docs/DEPLOYMENT.md),
[verified results and limits](docs/VERIFICATION.md), [bug fixes](docs/CHANGES.md)
and [third-party notices](docs/THIRD_PARTY.md). These supersede older operational
instructions below. This release has real Kokoro/Whisper HTTP test results, but
has not been publicly deployed or tested in mobile browsers. Do not treat older
"tests passed" claims as evidence of full production readiness.

Production uses one process and persistent storage. Docker installs the tested
Linux/Python 3.12 dependency lock. Google Cloud requires explicit opt-in and is
disabled by default. Models are downloaded separately, not included in this ZIP.

---

# VoxLeaf — Preloaded Audiobooks & Smart Bookmarks (v3)

This update adds **whole-book Kokoro pre-generation**, **rolling prefetch of upcoming passages**, and **exact-position bookmarking / automatic resume** to the existing free offline AI edition. It is a real backend/frontend update, not just a mockup.

## Windows update for your existing installation

Your current website folder is:

`G:\SSDownload\VoxLeaf_Audiobook_Website\VoxLeaf`

1. Stop VoxLeaf in the running PowerShell window with **Ctrl+C**.
2. Download and extract `VoxLeaf_Preloading_and_Bookmarks_Update.zip` (any folder is okay).
3. Open PowerShell **inside the extracted `VoxLeaf` folder**, containing `Update-Existing-VoxLeaf.ps1`.
4. Run:

   ```powershell
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
   .\Update-Existing-VoxLeaf.ps1 -Target "G:\SSDownload\VoxLeaf_Audiobook_Website\VoxLeaf"
   ```

5. Restart in the **original** folder:

   ```powershell
   cd "G:\SSDownload\VoxLeaf_Audiobook_Website\VoxLeaf"
   .\start-windows.ps1
   ```

6. Open `http://127.0.0.1:8000/` and refresh with **Ctrl+Shift+R** so the browser picks up the new JavaScript and CSS.

**The updater does not replace `.env`, `.venv`, `data/voxleaf.db`, uploaded books, or previously synthesized audio.** It makes a timestamped backup of the application code before replacing it. SQLite schema changes for bookmark timestamps and preparation jobs are automatic when the server starts. If you only installed Python 3.9 previously, complete the Python 3.12 / offline-model setup from the original edition before choosing Kokoro.

## Preparing a whole book

1. Log in, open a book, and choose a **local Kokoro narrator** (not a browser or Google Cloud voice).
2. Under **Prepare audiobook in advance**, choose **Prepare entire book**.
3. You can listen while preparation runs. The completion meter shows passages prepared. A **Stop preparing** button cancels the job between passages.
4. Prepared WAV clips are stored in the existing private `data/audio/` directory. Subsequent listening with the **same voice, language and speed** reuses the audio. Restarting preparation after interruption reuses previously prepared audio instead of re-generating it.
5. If you do not prepare a book in advance, the player still starts generating **up to three upcoming passages**, including the beginning of the next chapter, while the current clip plays.

Preparing a whole book can take considerable CPU time and **gigabytes of disk space** because generated Kokoro audio is WAV. The default cap is **4096 MB of cached audio per book**, configurable in your `.env` with `MAX_PRELOAD_AUDIO_MB=4096`. Preparation will stop with an error if free disk space falls below 256 MB. Changes to voice, reading speed, or language produce different cache keys and require separate pre-generation. Preload runs on the hosting PC and pauses if the server shuts down; the generated files stay intact. Open the reader and click Prepare again to resume from the cache after restarting.

**Important:** Prefetch removes audio *generation/buffering* waits in normal use once passages are ready, but separate browser media clips can still create a brief transition gap. Truly sample-accurate gapless audio would require a different continuous-audio player. Device/system voices do not produce audio files for server-side pre-generation. Google Cloud pre-generation is intentionally disabled in this UI to prevent accidental billable conversions.

## Automatic progress and manual bookmarks

- Reading progress saves when you pause, skip, switch books, seek, switch tabs, and approximately every **10 seconds** during playback. The browser also attempts a final save when you close the page.
- When you reopen the book, pressing Play resumes at the saved **chapter, passage, and timestamp** (for recorded audio). Device speech synthesis can only resume at the start of the saved passage because browser voices do not provide precise timing.
- The **Bookmark** button asks for an optional label and saves the exact media timestamp. Your **Saved moments** list jumps to that chapter/passage/time and begins playing. You can delete individual bookmarks.
- Existing saved chapter/passage bookmarks are migrated automatically; old bookmarks without a timestamp point to the start of their passage.
- The library and bookmarks are stored per user in the existing SQLite database.

## Prerequisites / troubleshooting

Kokoro and Whisper are optional model installs. They need a compatible Python environment (Python **3.12 is recommended**) plus the model downloads. If Kokoro is not ready, ordinary browser/device narration and bookmarks still work; the Prepare button remains disabled. The older `setup-offline-ai.ps1` is included. Start the server from the **original install folder**, not the extracted update ZIP.

If a new update does not appear, press Ctrl+Shift+R or clear the site's cached JavaScript. If preparing a large book stops, check the preparation status text, PowerShell log, free disk space, and the `MAX_PRELOAD_AUDIO_MB` setting.

## Tests

Run `python -m pytest -q` after installing the development requirements (`python -m pip install -r requirements-dev.txt`). The test suite covers existing upload and auth functionality, safe audio cache reuse, preloading as a background job, access isolation and saved bookmark timestamps. Inference is mocked in automated tests, so physical Kokoro voice quality and gap-free playback require testing on your own PC.

---

# VoxLeaf — AI-powered multilingual audiobook reader

VoxLeaf v2 adds **free local AI narration with Kokoro-82M** and **offline speech recognition with Whisper (faster-whisper)**, while keeping browser voices free and Google Cloud completely optional. The site is built with **FastAPI, HTML/CSS/JavaScript, and SQLite**. No speech API key is required for local AI. The models run **on the Windows PC hosting VoxLeaf**, not automatically on every visitor's phone. They require one-time downloads and take CPU, memory and disk space.

## Update your existing Windows installation (preserves your books)

The update ZIP contains a `VoxLeaf` folder, including **`Update-Existing-VoxLeaf.ps1`**.

Your original folder is `G:\SSDownload\VoxLeaf_Audiobook_Website\VoxLeaf`.

1. **Stop the current VoxLeaf server:** in the PowerShell window showing Uvicorn, press **Ctrl+C**.
2. Download and extract the **VoxLeaf_Offline_AI_Update.zip**. Open the `VoxLeaf` folder inside it; this is the **updated source**, not your old data folder.
3. Open PowerShell inside that newly extracted `VoxLeaf` folder. Run:

   ```powershell
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
   .\Update-Existing-VoxLeaf.ps1 -Target 'G:\SSDownload\VoxLeaf_Audiobook_Website\VoxLeaf'
   ```

   The updater makes a dated backup of the old app code and copies updated code into the **existing** install. It does **not** overwrite your `.env`, `.venv`, `data/voxleaf.db`, uploaded books, or saved audio.

4. In the **original** install folder, run the one-time AI installer:

   ```powershell
   cd 'G:\SSDownload\VoxLeaf_Audiobook_Website\VoxLeaf'
   .\setup-offline-ai.ps1
   ```

   It installs Python dependencies in the current virtual environment, then downloads Kokoro ONNX + voice data and Whisper base. This first-time step needs internet and **roughly 0.5–1 GB for model downloads, plus Python dependency space**. Don't close PowerShell while it downloads. To retry interrupted downloads, rerun the same script. For local Kokoro, **Python 3.10–3.13** is required; Python 3.12 is a good choice.

5. Restart the website:

   ```powershell
   .\start-windows.ps1
   ```

6. Open **http://127.0.0.1:8000/settings** and check **Free offline AI**. Kokoro and Whisper should both show **Installed · ready**. Open a book; choose **Free local AI · Kokoro** for its narrator. Select the microphone button to send a short command to **local Whisper**, which does not contact Google.

**Important:** This ZIP deliberately does **not** include the large model weights. The site still works with free device voices before you install them. After the initial download, local inference works without an internet connection (assuming the site, model files and dependencies are all on the host PC). Local models consume PC CPU/RAM and may run more slowly than cloud APIs.

### Speech modes and limitations

| Mode | Cost | Offline after setup? | What it does |
|---|---|---|---|
| **Kokoro (local)** | No Google speech fees | Yes, on host computer | Natural WAV audiobook narration, segment caching |
| **Whisper (local)** | No Google speech fees | Yes, on host computer | Five-second microphone voice commands |
| **Browser device voice** | No Google Cloud fees | Depends on OS/browser voices | Basic speech playback without AI model installation |
| **Google Cloud** | Metered | No | Optional Google voices, cloud STT, translation and Document AI OCR |

Local Kokoro narrates **the book's original language**; it does **not translate** the text. Google Translation still requires Google billing if enabled. Offline translation is not implemented. Recognition is initiated by clicking the microphone: it does not continuously listen. The Whisper base CPU model may be less accurate for some accents. There is **no guarantee** that every local voice will match Google in quality.

## What works now

- Account registration/login with salted PBKDF2 password hashes and HTTP-only, SameSite session cookies.
- One-click **guest library** with an original sample book.
- Private uploads for EPUB, selectable-text PDF, DOCX, legacy DOC (if `antiword` is installed), TXT, HTML, Markdown and basic RTF.
- EPUB reading-order parsing with spine, metadata, chapters; DOCX heading parsing; PDF text extraction; format checks and ZIP size/bomb limits.
- Reading panel with click-to-narrate paragraphs, chapters, saved progress, bookmarked locations and adjustable font/theme.
- Device speech via the browser's `SpeechSynthesis` (available even without Google credentials, if supported by your browser).
- Free local Kokoro ONNX WAV generation, dynamically available voice packs and local voice previews after model installation.
- Free Whisper CPU speech recognition for short microphone commands after model installation.
- Real optional Google Cloud Text-to-Speech MP3 synthesis, live voice list and voice previews when configured.
- On-demand audio segments with private local caching so repeated playback doesn't repeatedly call the provider.
- Optional Google Cloud Translation before synthesis in another language; translation caching per book.
- Optional scanned-PDF OCR using a configured Google Document AI OCR processor.
- Five-second microphone commands default to **local Whisper**; Google Speech-to-Text remains a separately confirmed, usage-based fallback (browser needs WebM/Opus or Ogg/Opus and microphone permission).
- Per-user storage, book count, translation and TTS character quotas. Account and book deletion remove associated local uploaded files and generated audio.
- Web UI with working library search, book text search API, voice studio, settings and responsive layout.

**Not implemented yet:** scalable Postgres / Cloud Storage / background job queues, waveform/word-level synchronization, persistent offline audio downloads, full PWA installation, pronunciation lexicons, full EPUB cover extraction, robust scanned-document layout reconstruction, email verification/password-reset infrastructure, and complete production security hardening. This MVP is **not a hosted deployment** and is not yet ready to operate as an unreviewed public multi-tenant commercial service.

## Run locally (Windows, Linux or macOS)

Requires **Python 3.11+** for the base app. Python 3.12 is recommended for optional local AI. Kokoro-ONNX currently supports Python below 3.14. You do **not** need Node.js or an API key to test the device-voice reading experience.

```bash
cd voxleaf
python -m venv .venv
```

Activate the environment:

```powershell
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
```

```bash
# Linux or macOS
source .venv/bin/activate
```

Install and run:

```bash
pip install -r requirements.txt
python -m uvicorn voxleaf.main:app --reload --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** in your browser. Choose **Try a sample**, open **The Art of Listening**, select a **Device** voice and press Play. To upload your own document, choose **Add a book**. For `.doc` files, install the `antiword` command or first save the file as `.docx`.

On Windows, you can also run `./start-windows.ps1` from PowerShell to create the virtual environment and launch the site automatically.

If you want to use Google services, copy `.env.example` to `.env` and follow the setup below. The application reads `.env` on startup, so restart the server after editing it.

```powershell
Copy-Item .env.example .env
```

## Connect genuine Google Cloud services

1. Create a project in the [Google Cloud Console](https://console.cloud.google.com/), enable billing, and set a budget and billing alerts.
2. Enable the required APIs in **APIs & Services → Library**:
   - **Cloud Text-to-Speech API** (`texttospeech.googleapis.com`) for narration and voice previews.
   - **Cloud Translation API** (`translate.googleapis.com`) for reading in another language.
   - **Cloud Speech-to-Text API** (`speech.googleapis.com`) for optional microphone commands.
   - **Document AI API** (`documentai.googleapis.com`) only for scanned PDFs.
3. Create a service account with the **minimum IAM permissions** needed to invoke these enabled services. For local testing, securely create a JSON key. **Never put the key in `static/`, commit it, or upload it to GitHub.** Avoid long-lived JSON keys in production; use Workload Identity/Cloud Run's attached service account instead.
4. In `.env`, set an **absolute server-side path** to the key and the project ID:

```dotenv
GOOGLE_APPLICATION_CREDENTIALS=/absolute/path/to/google-service-account.json
GOOGLE_CLOUD_PROJECT=your-project-id
```

On Windows, use a full Windows path (e.g., `G:\\secure\\voxleaf-key.json`) and restart the server. The application signs an OAuth 2.0 JWT using the private key **on the server**, requests a scoped access token, and uses that token to call Google's APIs. No credential is sent to the browser.

5. For scanned-PDF OCR, create a **Document OCR** processor in Document AI and add its processor ID and region:

```dotenv
GOOGLE_DOCUMENT_AI_LOCATION=us
GOOGLE_DOCUMENT_AI_PROCESSOR_ID=your-ocr-processor-id
```

6. To enable optional **Sign in with Google**, configure an OAuth consent screen and create a **Web application OAuth client**. In authorized redirect URIs add your actual callback URI, such as `http://localhost:8000/api/auth/google/callback`, and fill in:

```dotenv
GOOGLE_OAUTH_CLIENT_ID=your-web-client-id
GOOGLE_OAUTH_CLIENT_SECRET=your-client-secret
GOOGLE_OAUTH_REDIRECT_URI=http://localhost:8000/api/auth/google/callback
```

7. Restart, create an account, open **Voice studio** and check whether Google voices are returned. The site uses the live Google voice catalog rather than inventing available accents or voice identifiers.

**Important Google voice limitations:** Chirp 3 HD voices do not support speaking rate and pitch audio parameters through the regular v1 synthesis controls; VoxLeaf omits those parameters, uses browser playback-rate adjustment and hides the unsupported pitch slider. Other families' supported controls are sent to the API. Actual language availability depends on the voice catalog and account/region.

## Costs and safety limits

Google services are not unlimited or automatically free. The defaults in `.env.example` cap the text processed per user/month (e.g. 300,000 TTS characters, 200,000 translation characters). These are **application quotas**, not an absolute cloud spending cap. A stolen credential, other apps using the project, or concurrent requests can still incur charges. Set **Google Cloud budgets and service quotas** separately.

Google's published pricing (check the current pricing pages before launch) varies by voice type and service:

| Service | Metered by | Official pricing |
|---|---|---|
| Text-to-Speech | Characters and voice family (Chirp 3 HD, Neural2, WaveNet, etc.) | https://cloud.google.com/text-to-speech/pricing |
| Translation | Characters translated and edition | https://cloud.google.com/products/translate/pricing |
| Speech-to-Text | Recorded audio duration and model | https://cloud.google.com/speech-to-text/pricing |
| Document AI | Pages and OCR processor type | https://cloud.google.com/products/document-ai/pricing |

For example, at Google Cloud's published **Chirp 3 HD price of $30 per 1 million characters** (November 2026), 100,000 newly synthesized characters would be about **US$3** before other charges. Replaying a cached segment does not call Text-to-Speech again. Translating first may add translation charges. Previewing a voice also synthesizes text. **Device voices use browser capabilities and no Google Cloud tokens.**

## Storage and data flow

```
Browser
  ├── Login / guest account ───────> FastAPI / SQLite sessions
  ├── Upload EPUB/PDF/DOCX/etc. ───> File validation + private uploads
  │                                  └── Parsers → chapters → sentence segments
  │                                       └── (scanned PDF → Document AI optional)
  ├── Select voice and language ───> Kokoro (offline) / device voices / optional Google Cloud
  ├── Play segment ────────────────> [Google Translate if changed language]
  │                                  └── Google Cloud Text-to-Speech → cached MP3
  │                                       └── browser <audio> player
  ├── Local Kokoro narration ──────> Local ONNX CPU model → cached WAV segments
  ├── Device voice playback ───────> Browser speech synthesis
  ├── Voice command ───────────────> Microphone → local Whisper (or explicit Google fallback)
  └── Bookmark/progress ───────────> SQLite user records
```

The database and audio caches live under `DATA_DIR` (default `./data`). Uploaded files and audio are **never mounted as public static routes**; access is checked for each book. The application can run entirely on a single local machine. If using Docker, mount a persistent volume or data will be lost when the container is removed.

## Docker

```bash
docker build -t voxleaf .
docker run --rm -p 8000:8000 -v voxleaf-data:/app/data --env-file .env voxleaf
```

If you use a local JSON service-account key in Docker, mount it read-only into the container and point `GOOGLE_APPLICATION_CREDENTIALS` to that **container path**. A host path in `.env` will not exist automatically in the container.

For production, use a proper HTTPS reverse proxy and set `COOKIE_SECURE=true`. **Do not** embed a service account key in the image. For Cloud Run, prefer an attached service identity and set `GOOGLE_CLOUD_PROJECT` plus the runtime's managed identity environment; use a persistent external database and object storage before making the application multi-instance.

## Run tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
node --check static/app.js   # optional if Node.js is installed
```

The offline tests cover login/guest sessions, private access boundaries, EPUB/PDF/DOCX/text/HTML/RTF uploads, extracted chapter content, progress/bookmarks, upload validation, deletion and Google-unconfigured errors. Real paid Google API calls are **not run in the automated offline tests**; enable and verify those separately against your own project.

## Security/deployment checklist before public launch

- Use HTTPS, a secure cookie domain, secret management, appropriate Google IAM permissions and signed deployments.
- Add email verification, password reset, anti-CSRF tokens, authentication monitoring, account recovery and admin moderation.
- Sanitize/parsing-isolate potentially malicious PDFs, Office documents and ZIP containers inside sandboxed workers. Add antivirus scanning.
- Replace the single-host SQLite/filesystem architecture with PostgreSQL, private object storage, managed queues and isolated workers.
- Introduce rate limits distributed across servers, abuse protection, billing reconciliation, data-retention controls, backups and recovery testing.
- Validate publisher/rights policy and privacy/data processing obligations before accepting copyrighted or sensitive third-party documents at scale.
- Test actual cloud voices, languages, translations and OCR quality in your project's region. Speech recognition currently supports short microphone command recordings, not arbitrary-length uploads.
- Handle audio segment timing and synchronization as chapter/paragraph-based; it does not claim word-accurate alignment.

## Files

- `voxleaf/main.py`: FastAPI routes, authentication flow, books, bookmarks, quotas, audio.
- `voxleaf/processing.py`: document parsing and chapter-aware text segmentation.
- `voxleaf/local_speech.py`: local Kokoro and Whisper integration (CPU, thread-safe lazy model loading).
- `scripts/download-local-models.py`: model downloader from upstream GitHub and Hugging Face releases.
- `setup-offline-ai.ps1`: one-time installer for local AI dependencies and model files.
- `Update-Existing-VoxLeaf.ps1`: safe update script with code backup and original data preservation.
- `voxleaf/cloud.py`: optional service-account token auth and Google TTS/Translation/STT/Document AI REST calls.
- `voxleaf/db.py`: SQLite relational schema and transactions.
- `voxleaf/security.py`: hashed passwords, sessions, ownership checks.
- `static/index.html`, `static/styles.css`, `static/app.js`: responsive frontend, reader and player.
- `tests/test_app.py`: offline integration tests.
- `.env.example`: local/cloud configuration template.

The site is built as a genuine functional MVP, not a static page. Cloud audio/translation/OCR become available **only after your own Google Cloud project is configured**.


## Local AI references and license notes

- Kokoro ONNX wrapper: https://github.com/thewh1teagle/kokoro-onnx (MIT); upstream Kokoro-82M: https://huggingface.co/hexgrad/Kokoro-82M (Apache 2.0 model).
- faster-whisper: https://github.com/SYSTRAN/faster-whisper (MIT). Model weights downloaded from https://huggingface.co/Systran/faster-whisper-base ; check the model card for its license and restrictions before redistribution.
- No large third-party model weights are included in the ZIP; the downloader retrieves them separately.
- Automated tests mock inference to validate auth, routing, caching and no-Google paths. End-to-end **real model speech quality** must be verified after the models are downloaded to your PC.
