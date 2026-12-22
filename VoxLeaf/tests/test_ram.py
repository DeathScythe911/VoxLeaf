import time
import zipfile
import pytest
from voxleaf.local_speech import LocalSpeech, LocalSpeechError
from voxleaf.speech_worker import SpeechWorker


def test_voices_without_loading_model(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCAL_SPEECH_MODEL_DIR", str(tmp_path))
    with zipfile.ZipFile(tmp_path / "voices-v1.0.bin", "w") as out:
        for name in ["bf_test.npy", "af_test.npy", "metadata.json"]:
            out.writestr(name, b"")
    engine = LocalSpeech()
    assert [v["name"] for v in engine._voices_sync()] == ["local:af_test", "local:bf_test"]
    assert engine._tts is None and engine.narrator.process is None


def test_broken_voice_pack(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCAL_SPEECH_MODEL_DIR", str(tmp_path))
    (tmp_path / "voices-v1.0.bin").write_bytes(b"bad")
    with pytest.raises(LocalSpeechError):
        LocalSpeech()._voices_sync()


def test_worker_idle_restart_and_errors():
    worker = SpeechWorker("_tts_sync", .2)
    try:
        for _ in range(2):
            with pytest.raises(LocalSpeechError) as error:
                worker("hi", "invalid", "en-US", 1)
            assert error.value.status == 422
            deadline = time.monotonic() + 6
            while worker.process and time.monotonic() < deadline:
                time.sleep(.05)
            assert worker.process is None
    finally:
        worker.close()
