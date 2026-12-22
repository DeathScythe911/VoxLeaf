# VoxLeaf: installation and deployment

This is an improved implementation, not a verified public deployment. No hosting
account, server access, or DNS control was supplied. No billable resources were
activated. The built-in Sites host runs 128 MB JavaScript Workers and cannot run
this FastAPI / ONNX / Whisper application. Hosting only the UI there would not
satisfy the requirement.

## Recommended architecture

One Linux x86-64 VPS, preferably 4 CPU / 8 GB RAM, Docker Compose, Caddy HTTPS,
one Uvicorn process, SQLite WAL, one durable SQLite audio queue dispatcher,
private local persistent volume. The dispatcher runs as a supervised task inside
the application lifespan, processes one whole-book job at a time and resumes
queued/interrupted work after restart. It is not a separate distributed worker.
This deliberate small-group design avoids Redis/Postgres/object-store costs and
extra model copies. Do not run multiple application replicas or Uvicorn workers.
Move to Postgres, object storage and leased distributed workers before scaling.

Kokoro and Whisper have separate single-inference gates. Whole-book preparation
can be slower than listening on a busy CPU: prepare before listening for the most
reliable experience. Model downloads happen once, explicitly, before startup;
inference does not make paid calls. Models need several hundred MB of disk.
Memory depends on book, models, threads and concurrency; 8 GB is a conservative
starting recommendation, not a measured peak RAM guarantee.

## Costs checked 18 November 2026

| Option | Published compute baseline | Other costs and limits |
| --- | --- | --- |
| Hetzner CX33, EU, where available | EUR 8.49/month before VAT and IPv4 | Add IPv4, backups, taxes, domain and any storage/transfer overages. Budget roughly EUR 12–20/month plus domain for a small group; estimate, not a quote. Shared CPU and regional stock vary. |
| Render Docker web service, 2 CPU / 4 GB | USD 85/month | Persistent SSD USD 0.25/GB/month: 20 GB adds USD 5. Bandwidth/workspace charges can add more. 4 GB must be load-tested; 8 GB tier costs more. A disk is attached to only one service: keep dispatcher with app for this implementation. |

Official sources:
- https://docs.hetzner.com/general/infrastructure-and-availability/price-adjustment/
- https://www.hetzner.com/cloud/cost-optimized/
- https://render.com/pricing
- https://render.com/docs/compute-plans
- https://render.com/docs/disks

Free-tier sleep and ephemeral storage do not satisfy reliable private audiobook
hosting. At 64 kbit/s, MP3 uses about 28.8 MB/hour; 100 hours is about 2.9 GB.
Playing a 10-hour book transfers roughly 288 MB each time. WAV at 24 kHz mono
16 bit uses about 173 MB/hour. Storage, bandwidth and inference CPU are not free.

## Deploy on the VPS

1. Create an Ubuntu/Debian x86-64 server after reviewing its final price. Install
   Docker Engine and Compose from the official Docker packages. Use SSH keys.
   Allow SSH only from your admin IP; allow TCP 80/443 and optional UDP 443.
   Do not publish port 8000. Use a provider firewall as well as host controls.
2. Copy this extracted project to `/opt/voxleaf`. Create `.env` from
   `.env.example`, set `DOMAIN` to a hostname you control, and create DNS A
   (and AAAA only if IPv6 is configured) records pointing to the VPS.
3. Run `sh scripts/deploy.sh`. This builds the image, explicitly downloads
   models into the persistent volume, and starts the app and Caddy. Caddy obtains
   and renews public certificates when DNS and ports are correct. Downloads
   require outbound HTTPS access to GitHub and Hugging Face.
4. Check `docker compose ps`, `docker compose logs --tail=100 app caddy`, and
   `https://YOUR_HOST/api/health`. Confirm a secure session cookie via browser
   developer tools. Register disposable accounts from a phone and PC and perform
   every acceptance check in VERIFICATION.md before inviting friends.
5. Monitor container memory, free disk and generation status. Health endpoint
   checks HTTP availability; it does not prove model inference works. Keep
   security patches current. Runtime `ENABLE_GOOGLE_CLOUD=false` blocks paid
   Google speech/translation/OCR even if credentials exist. Compose deliberately
   does not inject credentials.

The container is non-root with a read-only root filesystem, bounded memory/CPU,
a private volume and temporary scratch space. Caddy applies a real request-body
limit even for chunked uploads. Keep all traffic through Caddy. The app uses
Secure/HttpOnly/SameSite cookies, origin/fetch-site checks and private API caching.
Trusted proxy IP handling is deliberately disabled: auth IP limits apply to the
reverse proxy's address, conservative for a small group. A busy group can hit a
shared login limit. Do not trust arbitrary forwarded IP headers to bypass it.

`APP_BASE_URL` is not consumed by this app; routes are relative. Google OAuth,
if deliberately configured, needs an exact HTTPS GOOGLE_OAUTH_REDIRECT_URI.
No Google credentials are needed for Kokoro or Whisper.

## Windows local installation/update

Use Python 3.12 including the `py` launcher. Run `start-windows.ps1`, then
`setup-offline-ai.ps1` once for AI. Install FFmpeg on PATH for compressed MP3;
without it local playback uses WAV. Run scripts from a trusted PowerShell window.
Local binding stays 127.0.0.1. No development server should be exposed publicly.

If .venv uses Python 3.9, stop VoxLeaf, rename .venv to .venv-old, and rerun.
Scripts check a Python file rather than a quoted `python -c` assertion:
Windows PowerShell can strip native argument quotes, turning the Local/Kokoro
error text into Python identifiers. This explains the observed NameError pattern;
the original failing terminal command was not supplied, so the exact historical
command cannot be conclusively reconstructed. The 3.9 incompatibility is separate.

For the existing installation, stop the server and run
`Update-Existing-VoxLeaf.ps1 -Target 'G:\SSDownload\VoxLeaf_Audiobook_Website\VoxLeaf'`
from the newly extracted package. It copies application files and backs up code
and the default data directory. It preserves .env, .venv, uploads and models.
If DATA_DIR points elsewhere, separately back up that full directory first.
Keep the backup private: it includes accounts and books.

## Backup and recovery

Back up before every update. For a Compose installation from `/opt/voxleaf`:

```sh
mkdir -p backups
chmod 700 backups
docker compose stop app
docker compose run --rm --no-deps -v "$PWD/backups:/backup" --user root app python scripts/backup.py /app/data /backup/voxleaf-backup.tar.gz
docker compose start app
```

Use a NEW output filename every run; the helper refuses overwrites. Stop app for
a consistent snapshot of database plus files. SQLite's backup API includes WAL
state. Archive excludes reproducible models, includes uploads and audio.
Copy `.env`, deployment files and your exact source release separately. Encrypt
backups before offsite transfer. Schedule nightly backups with your server's
scheduler after testing this sequence; no remote scheduler was available here.
Retain several generations. Offsite backup storage has its own cost.

Restore only into a stopped application and an empty/new volume, preserving the
old volume for rollback. Extract only a trusted archive you created; set owner
10001:10001, restore .env, download models if absent, then start and verify login,
audio and bookmarks. Backups contain absolute file paths in DB rows: Compose
uses `/app/data`, so restore into the same container path. Moving Windows data
to Linux requires rewriting books.file_path and audio_cache.file_path to their
new uploads/audio locations in an offline backed-up DB; do not merely copy it
and assume old G: paths work.

The added `books.progress_revision` column is an additive migration; existing
accounts and content remain. Old code tolerates the extra column, but restoring
old code and the matching pre-update data snapshot is the reliable rollback.
Do not delete the column in a live DB. Restart recovery changes running jobs to
queued; cancelled and completed rows stay unchanged.

## Exact remaining user action

Provide access to a provisioned Linux VPS and a DNS hostname you control, through
a secure connection mechanism, after approving the provider's actual monthly
price. Do not paste root passwords, SSH private keys or payment credentials in
chat. With those available, deployment and public HTTPS acceptance testing can
be completed. No domain purchase is mandatory if your provider supplies a usable
hostname with DNS control, but Compose requires a resolvable hostname for TLS.
