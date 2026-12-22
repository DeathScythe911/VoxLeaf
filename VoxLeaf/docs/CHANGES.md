# Significant bugs and fixes

| Problem / cause | Implemented correction | Regression evidence |
| --- | --- | --- |
| Python 3.9 env or ambiguous launcher selection | Explicit Python 3.12 creation; existing env version check; preserve .venv for manual rename | scripts/python-check.py; Windows execution unverified |
| PowerShell native -c quote stripping can turn explanatory text into Python identifiers | Version check in a Python file, no quoted inline assertion | Reviewed script; historical command unavailable |
| faster-whisper + PyAV 19 fails with metadata_errors TypeError | Pin tested av 16.1.0 | Real Whisper HTTP recognition |
| Credentials implicitly enable paid Google calls | ENABLE_GOOGLE_CLOUD must explicitly be true | test_cloud_credentials_do_not_enable_billing |
| Background asyncio task disappears at restart | SQLite queue dispatcher scans committed queued jobs; interrupted running rows requeue | queue restart test and real process restart |
| Cancellation during final inference overwritten as complete | Job writes cannot mutate cancelled rows | test_cancelled_job_is_not_relabelled_complete |
| Device/tab progress races silently lose newer listening position | Additive revision column and optimistic conflict checks in frontend/API | stale-device test |
| Bookmark jump discarded seconds; saved voice changed timestamp meaning | Restore resumeSeconds and snapshot narrator/language/speed/pitch | bookmark snapshot regression; audible browser seek unverified |
| Prefetch assumes every next chapter has three segments | Load real chapter metadata, traverse valid passages; cache chapter text | Syntax check; browser continuity unverified |
| Chapter transition waited for progress network write | Queue save without blocking next playback | Code correction; audible timing unverified |
| WAV storage growth; playback bypassed preload disk quota | 64 kbit MP3 when FFmpeg present; shared user quota/free disk checks | real encoding/cache/quota regression |
| Parallel upload quota race | Recheck count/bytes inside BEGIN IMMEDIATE after parsing | Transaction inspected; stress load unverified |
| Document parser runs inside web process | Child process, bounded Linux CPU/address space, wall timeout, concurrency gate | real format uploads; hostile XML regression |
| DOCX tables lost | Traverse paragraphs/tables in document order | table reading-order test |
| EPUB percent-encoded paths skipped / XML entity hazards | Decode internal href; defusedxml parsing | hostile XML regression; ordinary EPUB real HTTP |
| Updated PyMuPDF fitz alias prints warnings into parser JSON stream | Use supported pymupdf import and verify clean structured output | parser stdout regression and real upload tests |
| Nonfinite validation inputs could break error serialization or leak secrets | Finite bounded timestamp fields; validation errors omit supplied input | NaN/Infinity rejection regression |
| Secure cookie false default in production | Production defaults Secure and rejects explicit insecure config; TLS proxy and HSTS | Config inspection; public HTTPS unverified |
| Safari AAC microphone rejected | Add audio/mp4 recording and local recognition acceptance | Real WAV recognition; Safari hardware unverified |
| Native inference requests spawn waiting threads without bound | Async single-inference gates before offloading | Code inspection; concurrency stress unverified |
| Active inference finishes after book deletion | Recheck ownership before committing cache, remove orphan output | Code inspection; race stress unverified |
| Unbounded anonymous guest accounts on public server | Disable guests by default in production, conservative shared-IP auth rate limit | Config inspection; guest tests remain for local mode |
| Growing rate bucket map / expired sessions | Prune idle buckets and expired sessions; fail closed if map full | Code inspection |
| Corrupted cached model file accepted on size alone | Verify downloaded Kokoro files with SHA-256 manifest | Real downloaded model digest; retry paths unverified |

The original ZIP had 12 tests. Additive regression tests and an opt-in real AI
HTTP test now accompany the full source. Review VERIFICATION.md for test limits;
this is not a claim to have exhaustively found or fixed every possible bug.
