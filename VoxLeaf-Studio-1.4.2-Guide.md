# VoxLeaf Studio 1.4.2 · Discover

## Upgrade

Exit VoxLeaf including the tray icon. Back up the closed data folder, including browser-profile. Launch the unsigned **VoxLeaf-Studio-1.4.2.exe** directly on x64 Windows. Look for Studio 1.4.2 in the header and replace any old shortcuts. The launcher reuses compatible managed packages and verified models and needs internet for missing files. The default data location is `%LOCALAPPDATA%\VoxLeaf`. Use your existing account and data location. To roll back, close the app and restore the backup at the same path, then launch your earlier version. Restore the matching managed runtime if necessary.

On Linux extract **VoxLeaf-Studio-1.4.2-Source.zip** and keep its VoxLeaf directory. On Ubuntu or Debian with Python 3.12, venv, libxcb-cursor0, libnss3 and libgbm1 installed, run these commands inside that directory.

```sh
chmod +x start-desktop.sh
sh install-voxleaf.sh
sh start-desktop.sh
```

Linux data defaults to `~/.local/share/VoxLeaf`. This update targets the desktop reader. No website account, paid catalog subscription or Google key is needed for the offline index.

## Find a book

1. Open **Discover books** in the sidebar. For a quick test, search for *Pride and Prejudice* and select the Jane Austen title.
2. Choose **Get EPUB** to see details and **Download EPUB to library** to start. Check **Downloads** for status, cancellation, retry and access to the audio preparation manager. Cancel stops queued work or requests cancellation of a transfer. A file already being saved may finish. The transfer list lasts for this app session.
3. **Read now** opens an owned book. Matching by title and author is approximate. Imports also check the exact file digest. A heart saves a book to **Wishlist**. Viewed books, recent results, preferences and saved titles are local to this profile.
4. For a book without a direct download, open **Find sources**. Open Library borrowing, Google Books previews, Internet Archive, Standard Ebooks and series searches open in your browser. Availability and series order depend on the source. Other sources includes external links to LibGen and Z-Library. VoxLeaf does not log in to these sites or download from them.
5. In **Import settings**, paste a Gutenberg book page or a direct Standard Ebooks EPUB URL. Other hosts should be downloaded through your browser into your watched folder. Only import books you have permission to use. The free EPUB filter identifies Gutenberg editions and does not verify local copyright status or file availability.

## Catalog and privacy

The compressed local index contains 78,572 text entries from the [Project Gutenberg catalog](https://www.gutenberg.org/ebooks/offline_catalogs.html). These are metadata records. Book files require an internet connection for initial download. To search without network activity select Gutenberg offline, clear Year and leave online covers off. The local catalog supports title, author, genre and language. It is a snapshot and some entries may lack usable EPUBs.

All catalogues searches the local index and Open Library. Use Open Library for ISBN, year or series keywords. Popular and New releases use Open Library reading activity and publication metadata. Trending uses Gutendex, which may time out. When that happens the fallback list reflects local results, not live rankings. The maturity filter relies on subject tags and may miss content. Listening times are estimates. Recommendations use local reading, favorites, wishlist and browsing information.

Online search sends the terms and selected filters to the catalog. Online covers and details can disclose the titles you browse to the provider. External links use your default browser. No VoxLeaf session credentials are sent to external catalogues. Cached results and viewed details can be cleared under Import settings.

## Watched folder

Choose **Import settings → Open import folder**. Save permitted files there and enable automatic imports. The folder is under `Imports` in your VoxLeaf data directory and is separate for each account. Monitoring checks every 15 seconds while the app is running and signed in, including when minimized. It leaves originals in place. Remove originals separately if desired. Supported watched files include EPUB, PDF, DOCX, TXT, Markdown and CBZ. Only completed regular files are eligible. For large downloads, move the complete file into the folder after the browser finishes.

Automatic narration is off by default. Choose the first chapter or entire book to queue a matching installed local Kokoro voice for new Discover imports. Normal audio quotas apply. Use Downloads for preparation progress. Remote EPUB downloads have a 64 MB limit and the desktop app accepts up to 60 upload attempts per hour. A new guest session may have a different folder. Use a persistent account for a continuing collection.

## Developer notes

The source archive contains checks and release notes. Rebuild the index with `python scripts/build-catalog.py pg_catalog.csv` from the VoxLeaf directory using the [official CSV feed](https://www.gutenberg.org/cache/epub/feeds/pg_catalog.csv). The offline Qt test uses `python scripts/test-studio.py --layout-only` with the desktop development dependencies and model files installed. Add `--live-discover` to access the public Gutenberg EPUB, or `--folder-test` with a local copy of that EPUB in `../sample14.epub` to exercise imports. Run these two options separately.


## Search Z-Library

Select a title in Discover books. Choose z-lib.sk, z-library.im, z-library.sk or z-lib.fm from the domain selector. VoxLeaf remembers your selection for this profile. Under Find sources, choose Search Z-Library to send the title and available author to your selected site through the default browser. This is an external search. The site controls availability, sign-in and search results.


## Cover fix

Open Discover books and enable Online covers. Studio 1.4.2 observes visible cards, follows validated Open Library cover redirects and fits each image without cropping. A generated card stays visible while loading or when no cover is available. Run scripts/test-studio.py --layout-only --cover-test with the desktop model files and network access for the live onyx regression test.
