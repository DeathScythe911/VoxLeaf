import base64
import io
import json
import os
import wave
import zipfile
import httpx
import pymupdf
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from voxleaf import bridge, studio, processing


def test_private_chapter_transport(tmp_path, monkeypatch):
    monkeypatch.setattr(bridge, "address", lambda: "127.0.0.1")
    path = tmp_path / "chapter.wav"
    path.write_bytes(b"chapter data")
    invitation = bridge.start("reader", "book", {"chapter": 2}, [path])
    url = "http://" + invitation["address"]
    aes = AESGCM(base64.urlsafe_b64decode(invitation["key"] + "=="))
    with httpx.Client(trust_env=False) as c:

        def send(part):
            iv = os.urandom(12)
            data = iv + aes.encrypt(
                iv,
                json.dumps(dict(part=part, segment=4, seconds=32)).encode(),
                b"request",
            )
            r = c.post(url, content=data)
            assert r.status_code == 200
            return aes.decrypt(r.content[:12], r.content[12:], iv)

        assert json.loads(send(-1)) == {"chapter": 2}
        assert send(0) == path.read_bytes()
        assert send(-2) == b"ok"
        assert bridge.active.pop("reader")["result"]["seconds"] == 32


def test_sound_rules():
    assert studio.Recipe().compress is False
    assert studio.variant("a", {}) == studio.variant("a", {"power": "Turbo"})
    assert studio.variant("a", {"compress": True}) != "a"
    parts = list(
        studio.lines(
            "“UWI!” Mara said. [5] https://example.com",
            {
                "cast": {"Mara": "local:af_heart"},
                "lexicon": {"UWI": "you wee"},
                "clean": True,
            },
        )
    )
    assert parts[0][1] == "local:af_heart" and "you wee" in parts[0][0]
    assert "http" not in parts[1][0] and "[5]" not in parts[1][0]


def test_audio_and_comic():
    data = io.BytesIO()
    with wave.open(data, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(24000)
        f.writeframes(bytes(48000))
    assert processing.extract(data.getvalue(), ".wav", "Book.wav").title == "Book"
    raw = io.BytesIO()
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 50, 30), False)
    pix.clear_with(255)
    with zipfile.ZipFile(raw, "w") as z:
        z.writestr("10.png", pix.tobytes())
        z.writestr("2.png", pix.tobytes())
    assert len(processing.extract(raw.getvalue(), ".cbz", "Test.cbz").chapters) == 2
    assert processing.comic(raw.getvalue(), ".cbz", 0).startswith(b"\xff\xd8")
