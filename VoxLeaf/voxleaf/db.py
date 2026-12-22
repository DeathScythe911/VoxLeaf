import sqlite3
from contextlib import contextmanager
from .config import DB_PATH

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY, email TEXT UNIQUE, password_hash TEXT, display_name TEXT NOT NULL,
  google_sub TEXT UNIQUE, guest INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  expires_at TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS books (
  id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title TEXT NOT NULL, author TEXT, original_language TEXT NOT NULL DEFAULT 'en',
  format TEXT NOT NULL, file_path TEXT NOT NULL, byte_size INTEGER NOT NULL,
  chapter_count INTEGER NOT NULL, char_count INTEGER NOT NULL,
  narrator TEXT NOT NULL DEFAULT '', listening_language TEXT NOT NULL DEFAULT '',
  speed REAL NOT NULL DEFAULT 1.0, pitch REAL NOT NULL DEFAULT 0.0,
  progress_chapter INTEGER NOT NULL DEFAULT 0, progress_segment INTEGER NOT NULL DEFAULT 0,
  progress_seconds REAL NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  last_opened TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_books_owner ON books(user_id, last_opened DESC);
CREATE TABLE IF NOT EXISTS chapters (
  id TEXT PRIMARY KEY, book_id TEXT NOT NULL REFERENCES books(id) ON DELETE CASCADE,
  number INTEGER NOT NULL, title TEXT NOT NULL, char_count INTEGER NOT NULL,
  UNIQUE(book_id, number)
);
CREATE TABLE IF NOT EXISTS segments (
  id TEXT PRIMARY KEY, chapter_id TEXT NOT NULL REFERENCES chapters(id) ON DELETE CASCADE,
  number INTEGER NOT NULL, paragraph_index INTEGER NOT NULL, text TEXT NOT NULL,
  UNIQUE(chapter_id, number)
);
CREATE TABLE IF NOT EXISTS battery_pause(uid TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS recipes(book_id TEXT PRIMARY KEY REFERENCES books(id) ON DELETE CASCADE,settings TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS translations (
  cache_key TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  book_id TEXT NOT NULL REFERENCES books(id) ON DELETE CASCADE, translated_text TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS audio_cache (
  cache_key TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  book_id TEXT NOT NULL REFERENCES books(id) ON DELETE CASCADE,
  file_path TEXT NOT NULL, byte_size INTEGER NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS audio_cache_usage ON audio_cache(user_id,book_id,byte_size);
CREATE TABLE IF NOT EXISTS usage (
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  month TEXT NOT NULL, kind TEXT NOT NULL, characters INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(user_id, month, kind)
);
CREATE TABLE IF NOT EXISTS bookmarks (
  id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  book_id TEXT NOT NULL REFERENCES books(id) ON DELETE CASCADE,
  chapter INTEGER NOT NULL, segment INTEGER NOT NULL, seconds REAL NOT NULL DEFAULT 0, note TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS preload_jobs (
  book_id TEXT PRIMARY KEY REFERENCES books(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  voice TEXT NOT NULL, language TEXT NOT NULL, speed REAL NOT NULL,
  status TEXT NOT NULL DEFAULT 'queued', total INTEGER NOT NULL DEFAULT 0,
  completed INTEGER NOT NULL DEFAULT 0, bytes_generated INTEGER NOT NULL DEFAULT 0,
  error TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


def connect():
    conn = sqlite3.connect(DB_PATH, timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    return conn


def init_db():
    with connect() as db:
        db.executescript(SCHEMA)
        # Update older installations in place without replacing the user database.
        for table,field in [('preload_jobs','end_chapter INTEGER'),('audio_cache','chapter INTEGER'),('audio_cache','ticks TEXT'),('books','digest TEXT'),('books','trashed TEXT'),('books','description TEXT'),('preload_jobs','priority INTEGER NOT NULL DEFAULT 0'),('audio_cache','duration REAL'),('audio_cache','variant TEXT')]:
            if field.split()[0] not in {c['name'] for c in db.execute(f'PRAGMA table_info({table})')}:
                db.execute(f'ALTER TABLE {table} ADD COLUMN {field}')
        if 'chapter' not in {col['name'] for col in db.execute('PRAGMA table_info(preload_jobs)')}:
            db.execute('ALTER TABLE preload_jobs ADD COLUMN chapter INTEGER')
        if 'seconds' not in {col['name'] for col in db.execute('PRAGMA table_info(bookmarks)')}:
            db.execute('ALTER TABLE bookmarks ADD COLUMN seconds REAL NOT NULL DEFAULT 0')
        if 'progress_revision' not in {col['name'] for col in db.execute('PRAGMA table_info(books)')}:
            db.execute('ALTER TABLE books ADD COLUMN progress_revision INTEGER NOT NULL DEFAULT 0')
        bookmark_columns={col['name'] for col in db.execute('PRAGMA table_info(bookmarks)')}
        for name,kind in [('narrator','TEXT'),('listening_language','TEXT'),('speed','REAL'),('pitch','REAL')]:
            if name not in bookmark_columns:db.execute(f'ALTER TABLE bookmarks ADD COLUMN {name} {kind}')
        # Durable singleton dispatcher resumes interrupted work after process restart.
        db.execute("UPDATE preload_jobs SET status='queued', error='' WHERE status='running'")


@contextmanager
def transaction():
    conn = connect()
    try:
        conn.execute('BEGIN IMMEDIATE')
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def row_dict(row):
    return dict(row) if row else None
