import os
from pathlib import Path


def load_dotenv(path: Path = Path('.env')) -> None:
    if not path.is_file():
        return
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, val = line.split('=', 1)
        if key.strip() not in os.environ:
            os.environ[key.strip()] = val.strip().strip('"').strip("'")


if os.environ.get('APP_ENV') != 'desktop':
    load_dotenv()
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get('DATA_DIR') or BASE_DIR / 'data').resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)
(DATA_DIR / 'uploads').mkdir(exist_ok=True)
(DATA_DIR / 'audio').mkdir(exist_ok=True)
DB_PATH = DATA_DIR / 'voxleaf.db'
ENV = os.environ.get('APP_ENV', 'development')
COOKIE_SECURE = os.environ.get('COOKIE_SECURE', 'true' if ENV == 'production' else 'false').lower() == 'true'
MAX_UPLOAD = int(os.environ.get('MAX_UPLOAD_MB', '128' if ENV=='desktop' else '20')) * 1024 * 1024
MAX_USER_STORAGE = int(os.environ.get('MAX_USER_STORAGE_MB', '4096' if ENV=='desktop' else '200')) * 1024 * 1024
MAX_BOOKS = int(os.environ.get('MAX_BOOKS_PER_USER', '100'))
MAX_TTS_CHARS = int(os.environ.get('MAX_TTS_CHARS_PER_MONTH', '300000'))
MAX_TRANSLATION_CHARS = int(os.environ.get('MAX_TRANSLATION_CHARS_PER_MONTH', '200000'))
SUPPORTED_EXTENSIONS = {'.pdf', '.epub', '.docx', '.doc', '.txt', '.md', '.markdown', '.html', '.htm', '.rtf'}

if ENV == "production" and not COOKIE_SECURE:
    raise RuntimeError("Production requires COOKIE_SECURE=true and HTTPS.")

if ENV=='desktop':
    SUPPORTED_EXTENSIONS.update({'.mobi','.azw3','.cbz','.cbr','.mp3','.wav','.flac','.ogg','.m4a','.m4b'})
