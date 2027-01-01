# VoxLeaf and Discord

Studio 1.4.6 adds optional Rich Presence for Windows and Linux. Sharing starts off. Android beta 3 can send activity through your desktop on the same network.

## Set up the desktop

1. Start the Discord desktop app and sign in. Allow activity sharing in Discord's Activity Privacy settings.
2. Open VoxLeaf Studio → Settings → Discord Rich Presence. The VoxLeaf Application ID (1588578193512599615) is built in. If you previously supplied your own ID, clear the override under Advanced to return to VoxLeaf. Never enter a token, client secret or password.
3. Turn on Share activity. Leave Include silent reading checked for both reading and narration. Open a book. The desktop status reports whether Discord acknowledged the request. Visibility to other people also depends on Discord's settings.
4. To exclude a book before it is ever shared, disable silent reading and open the book without starting narration, and select Hide this book from Discord before starting playback. That choice persists in the local reader profile. Disabling sharing does not erase activity Discord has already recorded.

The desktop sends a title, author if known, chapter, approximate progress by chapter and passage, mode and session start. It does not send covers, paths, book text, audio, credentials or library contents. Reading appears in the activity details because Discord has no dedicated reading type. Leaving the reader, pausing or hiding the book clears desktop activity. If Android sharing is enabled, phone activity can then take its place. Closing VoxLeaf disconnects.

## Checking activity

If you see “Discord off” beneath the author, select Enable sharing and review the confirmation. To check the connection without opening a book, turn on Share activity in Settings and select Test Discord for 30 seconds. The sample clears when you leave Settings, stop the test or the timer expires. If Discord only shows the launcher name, try Advanced → Use Windows launcher for activity and repeat the test.

The reader displays Discord status under the author. Earlier builds lost the activity object when passing it from Qt WebEngine to Python. The reader now passes JSON and requests the registered voxleaf image. Fully quit older versions from the tray before launching the new build. If the app is waiting, check Discord is running under the same desktop account. If Discord accepted the activity but friends cannot see it, check Discord activity privacy and the custom ID override.

## Android via a nearby computer

Use the separately installed VoxLeaf Studio beta 3 app (org.voxleaf.studio). Keep older installations for their local libraries. This package does not migrate existing books, models or settings. The original signing key is required for in-place updates to org.voxleaf.pocket.

1. On a trusted private Wi-Fi network, enable Receive Android activity on the desktop and expand Pair Android. The desktop listens for encrypted UDP packets on port 18766 only when configured. Never forward this port to the Internet.
2. In the phone's Studio panel enter the computer's private IPv4 address and the 32-character pairing key. Choose Share via PC. Keep the key private. Replace key on the desktop revokes the previous pairing. Keep the clocks synchronized.
3. Read or play a book. The phone reports title and chapter while reading, or title and passage during playback. The desktop's silent reading switch applies only to the desktop. Hide individual phone books in the reader's Studio panel. Stop sharing on the phone or turn off the desktop receiver to disconnect. Phone activity expires within about 10 seconds after heartbeats stop.

Android requires the desktop app and Discord running on the PC. No native phone-only Discord login or background Discord service is included. Guest Wi-Fi isolation and firewall settings may prevent delivery. The phone sends one-way encrypted updates and cannot verify delivery.

## Verification

Run python -m pytest in VoxLeaf with desktop dependencies and PyAV installed. The IPC test uses a simulated client with a loopback transport fallback when Unix sockets are unavailable. Run python tests/relay.py from android after building, with ANDROID_JAR set to the SDK platform jar. This exercises the Java encryption code and Python receiver over UDP. For a manual check, use a second Discord account to verify the title, chapter changes, pause, private book and exit, then repeat from a paired phone.
