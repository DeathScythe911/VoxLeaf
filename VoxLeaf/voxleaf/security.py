import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException, Request
from .db import connect
from .config import COOKIE_SECURE

SESSION_DAYS = 30
COOKIE_NAME = 'voxleaf_session'


def hash_password(password: str):
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 260000)
    return f'pbkdf2_sha256$260000${salt.hex()}${derived.hex()}'


def verify_password(password, encoded):
    try:
        algo, iterations, salt, digest = encoded.split('$')
        if algo != 'pbkdf2_sha256': return False
        candidate = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), int(iterations))
        return hmac.compare_digest(candidate, bytes.fromhex(digest))
    except (ValueError, AttributeError):
        return False


def token_hash(token: str):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def new_session(db, response, user_id):
    db.execute('DELETE FROM sessions WHERE expires_at<?',(datetime.now(timezone.utc).isoformat(),))
    token = secrets.token_urlsafe(40)
    expiry = datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)
    db.execute('INSERT INTO sessions (token_hash,user_id,expires_at) VALUES (?,?,?)',
               (token_hash(token), user_id, expiry.isoformat()))
    response.set_cookie(COOKIE_NAME, token, httponly=True, secure=COOKIE_SECURE,
                        samesite='lax', max_age=SESSION_DAYS*86400, path='/')
    return token


def expire_session(request, response):
    token = request.cookies.get(COOKIE_NAME)
    if token:
        with connect() as db:
            db.execute('DELETE FROM sessions WHERE token_hash=?', (token_hash(token),))
    response.delete_cookie(COOKIE_NAME, path='/', httponly=True, secure=COOKIE_SECURE, samesite='lax')


def user_for_request(request: Request):
    token = request.cookies.get(COOKIE_NAME)
    if not token: return None
    with connect() as db:
        row = db.execute('''SELECT u.id, u.email, u.display_name, u.guest, u.google_sub
          FROM sessions s JOIN users u ON s.user_id=u.id
          WHERE s.token_hash=? AND s.expires_at>?''',
          (token_hash(token), datetime.now(timezone.utc).isoformat())).fetchone()
        return dict(row) if row else None


def require_user(request: Request):
    user = user_for_request(request)
    if not user:
        raise HTTPException(401, 'Please sign in to continue.')
    return user


def require_book(db, user_id, book_id):
    row = db.execute('SELECT * FROM books WHERE id=? AND user_id=? AND trashed IS NULL', (book_id, user_id)).fetchone()
    if row is None: raise HTTPException(404, 'Book not found.')
    return dict(row)


def new_id():
    return uuid.uuid4().hex
