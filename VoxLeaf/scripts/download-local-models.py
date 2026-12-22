"""One-time download of public speech models, with no keys or cloud API services.

Requires requirements-local-ai.txt. Run from setup-offline-ai.ps1, or explicitly:
  .venv/Scripts/python scripts/download-local-models.py
"""
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from urllib.request import urlopen, Request

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from voxleaf import config

MODEL_DIR = Path(os.environ.get('LOCAL_SPEECH_MODEL_DIR') or config.DATA_DIR / 'models').expanduser().resolve()
RELEASE = 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/'
FILES = {
    'kokoro-v1.0.onnx': (RELEASE + 'kokoro-v1.0.onnx', 50_000_000),
    'voices-v1.0.bin': (RELEASE + 'voices-v1.0.bin', 100_000),
}


def fetch(destination, url, min_bytes):
    expected=json.loads((ROOT/'scripts/model-checksums.json').read_text()).get(destination.name)
    def valid(path):
        if not path.is_file() or path.stat().st_size<min_bytes:return False
        if not expected:return True
        digest=hashlib.sha256()
        with path.open('rb') as stream:
            for chunk in iter(lambda:stream.read(1024*1024),b''):digest.update(chunk)
        return digest.hexdigest()==expected
    if valid(destination):
        print(f'Already downloaded: {destination.name} ({destination.stat().st_size // 1048576} MB)')
        return
    temp = destination.with_suffix(destination.suffix + '.part')
    temp.unlink(missing_ok=True)
    print(f'Downloading {destination.name} from the model publisher...')
    try:
        with urlopen(Request(url, headers={'User-Agent': 'VoxLeaf-local-setup/2.0'}), timeout=90) as response, temp.open('wb') as output:
            size = 0
            while chunk := response.read(1024 * 1024):
                size += len(chunk)
                output.write(chunk)
                if size % (32 * 1024 * 1024) < len(chunk):
                    print(f'  {size // 1048576} MB downloaded', flush=True)
        if not valid(temp):
            raise RuntimeError(f'Model is incomplete: only {size} bytes received.')
        temp.replace(destination)
    finally:
        temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--skip-tts', action='store_true')
    parser.add_argument('--skip-stt', action='store_true')
    args = parser.parse_args()
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    print('Local models location:', MODEL_DIR)
    if not args.skip_tts:
        for name, (url, minimum) in FILES.items():
            fetch(MODEL_DIR / name, url, minimum)
    if not args.skip_stt:
        destination = MODEL_DIR / 'whisper-base'
        destination.mkdir(parents=True, exist_ok=True)
        base='https://huggingface.co/Systran/faster-whisper-base/resolve/ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66/'
        for name in ('model.bin','config.json','tokenizer.json','vocabulary.txt'):
            fetch(destination/name, base+name, 1)
    print('\nSetup complete. Restart VoxLeaf and check Settings > Free offline AI.')
    print('After setup, Kokoro/Whisper inference runs without internet access.')


if __name__ == '__main__':
    main()
