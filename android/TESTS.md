# Android beta 2 verification

- Android Build Tools 35.0.0 and Java 21 built an APK for ARM64 and x86_64. APKSIG v3 verified. Package org.voxleaf.pocket, version code 201, min API 28, target API 35. The signer certificate matches the older Pocket APK.
- The build emitted warnings for deprecated Android APIs and Kotlin metadata newer than D8's metadata writer. This build uses Java and calls Kotlin through the JVM interfaces.
- JVM test with assertions enabled passed text chapter and passage splitting, generated DOCX and a real Gutenberg EPUB. Pride and Prejudice yielded title, Jane Austen, cover, 64 reading units including front matter and 711,348 extracted characters. The opening chapter sequence I–IV was inspected. The book is not included.
- The UI suite passed in Chromium at 360×780, 800×360 and 412×915 with a simulated Android bridge. Coverage includes layout, custom themes, fullscreen, passage-spanning search, chapter command parsing, bookmark timestamp restore, voice controls and dispatch of preparation. It does not test Android service calls.
- Both upstream archives passed the pinned SHA-256 checks. The Java extractor unpacked them. Linux Sherpa ONNX synthesized the command “Go to chapter five” at 24 kHz in three Kokoro voices (0, 1 and 4). Whisper Tiny English int8 recognized “Go to chapter 5.” three times.
- Pending on Android hardware: installation, Android WebView and file picker integration, audio generation and transitions, microphone input, media notification, battery behavior, cache recovery and paired transfers. PDF support and online imports need device validation. No claim of gapless playback.

## WebView startup regression

Beta 1 passed an inline data document to WebView, but the request interceptor returned a null stream for unrecognized URLs. Some devices showed ERR_INVALID_RESPONSE. Beta 2 requests a fixed local index.html with explicit status, MIME and encoding, and returns a real 404 stream for unknown resources. No remote server is needed.

Run `python tests/startup.py VoxLeaf-Android.apk` with Python Playwright and Chromium. This checks the entry path, DEX and assets inside the signed APK. In offline Chromium, the bookshelf, four navigation buttons and Add book callback passed on two launches. This test simulates the Android bridge and local routing. A physical Android WebView test is still pending.
