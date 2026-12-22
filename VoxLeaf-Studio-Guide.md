# VoxLeaf Studio

## Upgrade on Windows x64

Close any running VoxLeaf window, including the tray icon. Make a copy of your closed data folder before the first start. Launch **VoxLeaf-Studio-1.4.2.exe** and keep that file as the new launcher. It is an unsigned build. Follow your normal Windows security checks. No payment, cloud account, Python installation or terminal commands are required. Installing missing runtime dependencies and models requires internet. Allow several GB for installation plus your books and audio. The local models alone occupy about 479 MiB here.

The new launcher installs app code in %LOCALAPPDATA%\VoxLeafDesktop\lean-1\studio-1.4.2. Earlier launchers still open earlier editions. Studio 1.4.2 keeps the shared Python runtime on uninstall. Keep personal code edits elsewhere. The launcher reuses the private Python environment, checks the offline package cache first and verifies model checksums during setup. An old manually installed project or virtual environment stays separate. Existing desktop data remains under %LOCALAPPDATA%\VoxLeaf unless you previously overrode VOXLEAF_DATA_DIR. Use the same profile and login. A guest is a local session.

Hold **Shift while starting the EXE** to choose the parent folder for the runtime and then a parent for data. The native folder picker uses built-in Windows PowerShell. Select private, trusted local folders. Each picker appends VoxLeafDesktop or VoxLeaf. Cancel leaves that path unchanged. Different data locations open separate libraries. This option does not move existing files or rewrite absolute paths in an existing database. Keep your previous data location for a normal upgrade. Reconnect removable drives before launching. Preferences are in %LOCALAPPDATA%\VoxLeaf-locations.txt. An explicit VOXLEAF_DATA_DIR takes priority.

For rollback, close VoxLeaf and restore the previous runtime and matching closed data copy at their original locations. Keep the new data until you verify the restore. Database additions include a per-book recipe table, upload digests, cache timing/chapter fields and the end of a preparation range.

## Linux desktop

Extract VoxLeaf-Studio-Source.zip. On Debian or Ubuntu, install Python 3.12 with venv, libxcb-cursor0, libnss3, libgbm1 and system libarchive for optional RAR support. Run the following inside the extracted VoxLeaf folder.

```sh
chmod +x start-desktop.sh
sh install-voxleaf.sh
sh start-desktop.sh
```

The application menu shortcut uses the extracted directory. Keep that directory. Data defaults to ~/.local/share/VoxLeaf. To select a different data parent before installation, set XDG_DATA_HOME for both setup and future launches.

## Find the new controls

Open a book and choose **Listening tools** beside the bookmark controls. In fullscreen use **Tools**.

- **Narration & voices** lets you preview a same-language Kokoro mix, save a preset for the selected base voice, assign actors to named speakers and add word=pronunciation lines. Apply changes to the book. Change the base narrator in the main reader. An actor is selected by finding a name near paired quotation marks. Untagged or ambiguous speech may use the wrong speaker. Expressive mode uses punctuation, speed changes and pauses. It cannot infer a full emotional performance. Clean text skips common noise patterns. PDF import also filters repeating edge blocks. Review the result before preparing long books.
- **MP3 compression is off by default.** Enable Compress new audio to MP3 and apply it per book. Standard Kokoro WAV is about 173 MB per hour, mono 64 kbps MP3 about 29 MB per hour. Existing recordings stay intact. Voice, mix, dictionary, compression and speed changes may require preparing fresh audio. Old versions are reusable when you restore matching options. A separate MP3 or M4B export always encodes a copy.
- **Performance** offers Eco, Balanced and Turbo. The stock installer uses the CPU. GPU requires a compatible ONNX Runtime installation advertising CUDA or DirectML, plus working drivers. Availability checks do not measure actual acceleration. Warm-up, speed and memory depend on hardware. Voice recognition uses CPU. Sleeping workers release model memory.
- **Prepare, export & storage** can queue a chapter range, up to 12 active desktop books and one job per book. Jobs share one narration worker. Pause cancels pending work while keeping completed passages. Resume rescans the cache. The ETA appears as progress changes. Automatic preparation runs after opening or entering a chapter when the book has no active job. Optional cleanup removes cached chapters older than the previous chapter on navigation. Legacy recordings without chapter metadata need a manual clear. Clear audio only stops that book’s queue and keeps the uploaded document. Check free space before encoding a whole book. The default desktop cap is 8 GiB of cached audio per user with a 1 GiB low-space guard on new synthesis. Very long books may require smaller ranges or MP3 mode.
- Choose the same voice, speed and settings used to prepare the recording. **Save MP3** exports the current prepared chapter. **Save whole book as M4B** requires every chapter and writes chapter markers. Large exports require additional temporary space and memory. Chapter exports and phone sharing accept up to 512 MiB of prepared chapter audio.
- **Reading & ambience** includes facing pages on wide screens, an installed font family, spacing, margins, an image background, a focus dimmer, paragraph ruler, fade, four synthesized soundscapes and a three-band equalizer. Follow spoken words uses Kokoro phoneme timings grouped into words. It approximates word matches after substitutions and falls back to a proportional estimate for older recordings. Use arrow keys to pan facing pages. Select text within one paragraph to highlight and annotate it. Confirmed dictionary lookup opens the selected word on Wiktionary in your browser.
- **Sleep & playback** includes a timed fade, end-of-paragraph or end-of-chapter stop, 10/15/30/60 second skip and optional eight-second rewind after a minute paused. Crossing a passage boundary with a skip moves to the adjacent passage. Media keys depend on Qt and OS support. Mini player is always on top. Choose Return to leave it. The tray icon restores the window.
- **Voice commands** include “Prepare next five chapters”, “Skip ahead thirty seconds”, “Go to last bookmark”, “Change narrator to Heart”, “Set speed to 1.5 times”, “Bookmark note important clue”, “Sleep thirty minutes”, “Time left” and “Full screen”. The optional Hey VoxLeaf mode runs local Whisper in five-second windows while a book is open. Say the wake phrase and command in one window. It can miss commands between recordings and increases CPU use. Use headphones to reduce feedback. Turn it off under Sleep & playback.
- **Library** supports drag and drop, bulk import, shelves, favorites, reading status, list or grid and sorting. Right-click a card or use Edit book to customize it. Series sorting uses your label or a title prefix. New duplicate checks compare exact bytes of Studio imports within the current library. Existing pre-upgrade imports may lack digests. Limit per desktop file is 128 MiB by default, with independent archive safety limits. Some large documents or audio files may still be rejected.
- EPUB, DOCX, PDF and text remain the primary reading formats. Comics show image pages without speech or OCR. CBZ supports common raster images. CBR needs a compatible native libarchive with RAR support, which may be missing on Windows. Unprotected MOBI and AZW3 use the installed MuPDF MOBI reader where compatible. Convert unsupported titles to EPUB first. Original MP3, WAV, FLAC, Ogg, M4A and M4B recordings require a codec available in Qt. They play as one recording without AI or imported chapter navigation. MP3 and WAV are the safest choices.
- Save named gradients in **Theme collection**, rename, delete, export and import JSON. Configure and randomize light and dark colors in Settings. **Listening journal** includes recent chapter positions, goals, estimated words and finish, a streak, weekly and monthly charts, milestones and a yearly summary. It measures playback time on this device. Theme collections, journal, shelves, covers, highlights and display preferences use local browser-profile storage. Keep the profile and avoid filling its storage with large images.

## VoxLeaf Pocket for Android

This is an experimental companion for Android 9 and above. Install VoxLeaf-Pocket.apk only on a device where you trust the package. It has its own signing certificate. This build was compiled and signature-verified, with no physical phone test. Keep the phone unlocked during transfer.

1. Put your phone and desktop on the same trusted private IPv4 Wi-Fi network. Use the desktop to prepare a chapter. For the smallest download, opt into MP3 **before** preparing it.
2. Choose Listening tools → Prepare, export & storage → Send to Android. Confirm access for this chapter only. Allow the desktop through the firewall on your private network if prompted. Do not forward ports on the router. The private reader API stays on loopback.
3. Enter the displayed address including its port and the case-sensitive key in Pocket. Tap Receive chapter. The separate local connection sends encrypted messages over HTTP. The temporary key expires in ten minutes. Keep it private. Closing just the dialog does not immediately cancel pairing. Use End transfer or quit VoxLeaf.
4. Play the saved chapter offline. Tap Add bookmark to mark a location. Pocket stores private copies until removed. Each chapter downloads separately. To refresh a downloaded copy, send your progress back first, then remove the copy and download again.
5. For a return transfer, open the same prepared chapter with the same voice, recipe and speed on desktop and start sharing again. Enter the fresh address and key on the phone. Tap Send position and phone bookmarks. On the computer choose Receive phone progress and confirm replacement. Desktop bookmarks are included at download time. This is a manual merge of positions and new markers, with no background replication of edits or deletions. Up to 100 desktop bookmarks per chapter are transferred. If a connection expires, pair again.

No paid API or public server is required. The app does not install a GPU runtime automatically. The requested section 8 was excluded from new development.

## Updated bookshelf

Continue reading appears once a book has listening progress. Show filters books and shelves. Sort includes Recently added and Group series. The view button switches between List and Grid. Open More for Select, New shelf, Recently deleted, Journal, Themes and Preferences. Your shelves appear below the toolbar.

See VoxLeaf-Verification.md for test coverage.


## Search Z-Library

Select a title in Discover books. Choose z-lib.sk, z-library.im, z-library.sk or z-lib.fm from the domain selector. VoxLeaf remembers your selection for this profile. Under Find sources, choose Search Z-Library to send the title and available author to your selected site through the default browser. This is an external search. The site controls availability, sign-in and search results.


## Cover fix

Open Discover books and enable Online covers. Studio 1.4.2 observes visible cards, follows validated Open Library cover redirects and fits each image without cropping. A generated card stays visible while loading or when no cover is available. Run scripts/test-studio.py --layout-only --cover-test with the desktop model files and network access for the live onyx regression test.
