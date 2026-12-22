"""Opt-in live HTTP integration test. Requires installed models and ffmpeg.
Uses a temporary database and starts/restarts an actual Uvicorn subprocess.
No cloud APIs or private user files are used. Run from the project root.
"""

import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import zipfile
import httpx
import pymupdf as fitz
from docx import Document

ROOT = Path(__file__).resolve().parent.parent
MODELS = Path(os.environ.get("LOCAL_SPEECH_MODEL_DIR", ROOT / "data/models")).resolve()
BASE = "http://127.0.0.1:18765"


def epub():
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr(
            "META-INF/container.xml",
            '<container><rootfiles><rootfile full-path="book.opf"/></rootfiles></container>',
        )
        z.writestr(
            "book.opf",
            '<package xmlns:dc="http://purl.org/dc/elements/1.1/"><metadata><dc:title>Real Narration Test</dc:title><dc:language>en</dc:language></metadata><manifest><item id="a" href="a.html"/><item id="b" href="b.html"/></manifest><spine><itemref idref="a"/><itemref idref="b"/></spine></package>',
        )
        z.writestr(
            "a.html",
            "<h1>Chapter One</h1><p>Welcome to VoxLeaf. This is the first chapter of our audiobook.</p>",
        )
        z.writestr(
            "b.html",
            "<h1>Chapter Two</h1><p>The story continues. Save your place and return to listen tomorrow.</p>",
        )
    return b.getvalue()


def wait_job(c, book):
    for _ in range(300):
        job = c.get(f"/api/books/{book}/preload").json()["job"]
        if job and job["status"] in ("failed", "complete"):
            return job
        time.sleep(0.2)
    raise AssertionError("Job timed out")


def main():
    report = {}
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="voxleaf-live-") as data:
        env = {
            **os.environ,
            "DATA_DIR": data,
            "LOCAL_SPEECH_MODEL_DIR": str(MODELS),
            "APP_ENV": "desktop",
            "COOKIE_SECURE": "false",
            "ENABLE_GOOGLE_CLOUD": "false",
            "AUDIO_COMPRESSION": "mp3",
            "OMP_NUM_THREADS": "2",
        }
        log = open(Path(data) / "server.log", "w")
        process = None

        def boot():
            proc = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "voxleaf.main:app",
                    "--port",
                    "18765",
                ],
                cwd=ROOT,
                env=env,
                stdout=log,
                stderr=log,
            )
            for _ in range(150):
                try:
                    if (
                        httpx.get(BASE + "/api/health", trust_env=False).status_code
                        == 200
                    ):
                        return proc
                except httpx.HTTPError:
                    pass
                if proc.poll() is not None:
                    raise AssertionError("Server failed; inspect server.log")
                time.sleep(0.1)
            proc.terminate()
            raise AssertionError("Startup timed out")

        def stop(proc):
            proc.terminate()
            proc.wait(timeout=90)

        try:
            process = boot()
            with httpx.Client(
                base_url=BASE, trust_env=False, timeout=120
            ) as c, httpx.Client(base_url=BASE, trust_env=False, timeout=120) as other:
                for client, email in [
                    (c, "owner@example.com"),
                    (other, "other@example.com"),
                ]:
                    assert (
                        client.post(
                            "/api/auth/register",
                            json={
                                "email": email,
                                "password": "disposable-test-password",
                                "name": "Test Reader",
                            },
                        ).status_code
                        == 200
                    )
                assert c.get("/api/config").json()["local_stt_ready"]
                assert not c.get("/api/config").json()["cloud_ready"]
                voices = c.get("/api/voices").json()["voices"]
                report["voices"] = len(voices)
                doc = Document()
                doc.add_heading("Chapter One", 1)
                doc.add_paragraph("The document is ready for narration.")
                b = io.BytesIO()
                doc.save(b)
                pdf = fitz.open()
                page = pdf.new_page()
                page.insert_text((60, 60), "The PDF document is ready for narration.")
                rawpdf = pdf.tobytes()
                pdf.close()
                ids = []
                audio_body = {
                    "chapter": 0,
                    "segment": 0,
                    "voice": "local:af_heart",
                    "language": "en-US",
                }
                for name, raw in [
                    ("test.epub", epub()),
                    ("test.docx", b.getvalue()),
                    ("test.pdf", rawpdf),
                ]:
                    r = c.post("/api/books", files={"file": (name, raw)})
                    assert r.status_code == 201, r.text
                    book = r.json()["book_id"]
                    ids.append(book)
                    audio = c.post(f"/api/books/{book}/audio", json=audio_body)
                    assert audio.status_code == 200, audio.text
                    assert audio.headers["content-type"].startswith("audio/wav")
                    decoded = subprocess.run(
                        ["ffmpeg", "-v", "error", "-i", "pipe:0", "-f", "null", "-"],
                        input=audio.content,
                        capture_output=True,
                    )
                    assert decoded.returncode == 0
                    assert (
                        other.post(
                            f"/api/books/{book}/audio", json=audio_body
                        ).status_code
                        == 404
                    )
                book = ids[0]
                root = f"/api/books/{book}/"
                assert (
                    c.post(
                        "/api/books", files={"file": ("again.pdf", rawpdf)}
                    ).status_code
                    == 409
                )
                assert c.get(root + "studio").json()["recipe"] == {}
                assert other.get(root + "studio").status_code == 404
                assert other.delete(root + "cache").status_code == 404
                opts = dict(voice="local:af_heart", language="en-US", speed=1)
                recipe = dict(
                    **opts,
                    second="local:af_bella",
                    mix=40,
                    cast={"Mara": "local:af_alloy"},
                    lexicon={"VoxLeaf": "Vox Leaf"},
                    normalize=True,
                    clean=True,
                    expressive=True,
                    compress=True,
                    power="Eco",
                )
                assert c.post(root + "studio", json=recipe).status_code == 200
                test = c.post(root + "studio", json=dict(recipe, preview=True))
                assert test.content.startswith(b"RIFF"), test.text[:250]
                assert (
                    c.post(
                        root + "preload", json=dict(opts, chapter=1, end_chapter=0)
                    ).status_code
                    == 422
                )
                assert (
                    c.post(
                        root + "preload", json=dict(opts, chapter=0, end_chapter=1)
                    ).status_code
                    == 202
                )
                job = wait_job(c, book)
                assert job["status"] == "complete", job
                timing=c.post(root+"timeline",json=audio_body).json()
                assert set(timing["ready"])=={0,1} and timing["times"]["0"]>0,timing
                assert (
                    c.post(root + "audio", json=audio_body)
                    .headers["content-type"]
                    .startswith("audio/mpeg")
                )
                export = c.post(root + "export", json=audio_body)
                assert export.status_code == 200, export.text[:200]
                assert not subprocess.run(
                    ["ffmpeg", "-v", "error", "-i", "pipe:0", "-f", "null", "-"],
                    input=export.content,
                ).returncode
                import av

                m4b = c.post(root + "export?whole=true", json=audio_body)
                with av.open(io.BytesIO(m4b.content)) as f:
                    assert len(f.chapters()) == 2, f.chapters()
                assert json.loads(
                    c.post(root + "audio", json=audio_body).headers["X-Word-Times"]
                )
                assert c.post(root + "studio", json=opts).status_code == 200
                assert c.post(root + "audio", json=audio_body).content.startswith(
                    b"RIFF"
                )
                assert c.delete(root + "cache").json()["removed"] >= 3
                assert c.get(root.rstrip("/")).status_code == 200
                print(
                    "PASS: WAV default, owner checks, duplicate, mixed voices, MP3 option, range, export, restore WAV and clear cache"
                )
        finally:
            if process:
                stop(process)
            log.close()


if __name__ == "__main__":
    main()
