# VoxLeaf for Android · 2.0.0 beta 2

A standalone Android reader based on VoxLeaf Studio 1.4.2. It uses the original Pocket application ID, transfer protocol and signing identity. Installing over the original signed Pocket app should preserve paired chapters. Keep the original documents and a copy of any desktop data. Android app storage is local and uninstallation removes it.

## On your phone

1. Download the APK from the private GitHub release or the provided file. Use Android 9 or newer on ARM64, including Galaxy S24+, or x86_64. Install only if the signer and source are trusted. This is a privately signed test build.
2. Tap **Add book** to pick an EPUB, text PDF, DOCX, UTF-8 TXT or Markdown file. The app stores extracted text and a thumbnail in its private folder. No full-storage permission is needed. The import ceiling is 80 MB, 8 million characters, 4,000 chapters, 3,000 PDF pages and 96 MB of expanded document parts. Some layout, footnotes and headings may be lost. No OCR, DRM or password unlocking.
3. In **Studio**, install **Kokoro** once over Wi-Fi or select an installed Android offline voice. Kokoro is the preferred narrator once installed. It offers 11 English voices identified by number. If no voices appear, install offline voice data in Android's speech settings and reopen Studio. The phone does all synthesis. First playback can take longer on slower devices.
4. Open a book, choose a chapter or tap a passage. The bottom controls add a bookmark, step by passage, play, pause and toggle immersive reading. The scrubber covers the current passage. Tap the waveform for voices, speed, preparation, a sleep timer or deletion. The search icon finds words and phrases. Saved positions are per book and include milliseconds within the passage. When changing voice, the passage starts over because timings differ.
5. Optional **Whisper** runs offline. Tap the microphone in the reader and allow recording. Speak within five seconds. Try “Go to chapter five”, “next chapter”, “play” or “bookmark”. Listening pauses during recognition. No recording is saved. Use chapter numbers for titles that are hard to recognize.
6. **Discover** searches the bundled Gutenberg catalogue. Tap **Get EPUB** for an online import or use **Open Library** for an external search. Check copyright in your country first. Online covers are opt-in and send selected result IDs to Gutenberg. The catalogue does not include every commercial book.
7. **Themes** stores separate light and dark palettes. Choose a preset, adjust three colors or randomize. Each mode has a reset button.

## Data and storage

Kokoro requires a 305 MiB transfer and about 354 MiB installed. Whisper requires 113 MiB to download and about 99 MiB installed. Allow at least 1 GB free during setup. The packs come from k2-fsa/sherpa-onnx on GitHub. VoxLeaf checks their SHA-256 digests before extraction. If an installation is interrupted, retry from Studio. Installed models are reused. Model files are excluded from the APK and source.

Prepared audio is WAV. Kokoro at 24 kHz mono uses about 173 MB per hour. A 1.5 GB per-book audio cap and a 250 MB free-space guard stop generation when reached. Use **Clear prepared audio** to reclaim space. This preserves bookmarks and text. Keep the app open while preparing. Cancellation takes effect after the current passage. Repeat preparation to reuse finished passages. During playback, one passage is prepared ahead. Slower phones can still pause between passages.

**Studio → Desktop transfers** opens the original Pocket companion for separately downloaded desktop chapters and manual position/bookmark return over a trusted home network. The application permits cleartext transport for this private IPv4 feature, with AES-GCM encrypted payloads. The online catalogue and model downloads use HTTPS. No cloud accounts or automatic device synchronization. Android's speech engine is a separate system component. Only offline-labelled voices are offered.

## Build from source

Linux requirements include JDK 21, Android SDK platform 35, Build Tools 35.0.0, bash, curl, sha256sum, zip and unzip. Set ANDROID_HOME to the SDK directory. Run from the extracted project root.

```sh
read -rs -p 'Signing password: ' PASS
export PASS
export KEY="$HOME/voxleaf-private.jks"
EMULATOR=1 bash build.sh
unset PASS
```

The build fetches checksum-pinned libraries, compiles Java and local HTML assets, packages native Sherpa ONNX and verifies the APK. EMULATOR=1 includes both x86_64 and arm64-v8a. Omit it for arm64 only. A new signing key is created if the given path does not exist. Back it up privately. A different signing key cannot update an existing installation. Never commit credentials or key files. No original signing key is included.

## Checks

- Run `bash test.sh` after building for JVM text and DOCX extraction checks. Pass a path to a long EPUB with art to check the spine and cover.
- Install Python Playwright and Chromium. Run `python tests/ui.py` with CHROME set to the browser executable if needed. This exercises the UI using a simulated phone bridge.
- For optional model testing, run `TEST_MODELS=1 bash fetch.sh`, then `ANDROID_JAR="$ANDROID_HOME/platforms/android-35/android.jar" bash test-models.sh`. Install sherpa-onnx 1.12.26 and numpy in a Python environment and run `python smoke.py`. This uses Linux inference and the same two model packs extracted by Java. Android uses the 1.12.14 native library.
- Before wider distribution test installation, file picking, actual voice rendering, microphone permissions, background playback, headphone disconnect, screen rotation, resuming after force-stop and transfer on real hardware. This beta does not establish device compatibility, playback latency, battery life or feature parity with every desktop tool.

See assets/notices.txt for dependencies. The packaged WebView loads the app interface only. Android services own the book storage, speech and playback.
