"""VoxLeaf FastAPI app: actual document processing, encrypted-session auth and Google Cloud APIs."""
import asyncio
import hashlib
import json
import logging
import os
import re
import shutil
import secrets
import time
import zipfile
import subprocess
import sys
from contextlib import asynccontextmanager
from functools import lru_cache
from bisect import bisect_right
from collections import defaultdict, deque
from itertools import groupby
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
import httpx
from fastapi import FastAPI, Depends, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware
from . import config, studio, processing, comfort
from typing import Literal
from .cloud import google, CloudError
from .local_speech import local_speech, LocalSpeechError
from .db import connect, init_db, transaction
from .processing import (
    MAX_TEXT_CHARS, Chapter, Extracted, detect_language, extract,
    segments_for_chapter, split_plain, validate_file_bytes,
)
from .security import (COOKIE_NAME, hash_password, verify_password, token_hash, new_session,
                       expire_session, user_for_request, require_user, require_book, new_id)

log = logging.getLogger('voxleaf')
init_db()
@asynccontextmanager
async def lifespan(app):
    # One process only: SQLite is the durable queue, not the Python task map.
    loop=asyncio.get_running_loop()
    wakeups[loop]=asyncio.Event()
    await asyncio.to_thread(purge_bin)
    dispatcher = asyncio.create_task(dispatch_preloads(wakeups[loop]))
    try:
        yield
    finally:
        wakeups.pop(loop,None)
        dispatcher.cancel()
        tasks = list(preload_tasks.values())
        for task in tasks: task.cancel()
        await asyncio.gather(dispatcher, *tasks, return_exceptions=True)


app = FastAPI(lifespan=lifespan, title='VoxLeaf API', version='2.0.0', docs_url='/api/docs', redoc_url=None)
app.mount('/static', StaticFiles(directory=str(config.BASE_DIR/'static')), name='static')
rate_buckets = defaultdict(deque)
audio_locks = {}
preload_tasks = {}
wakeups = {}
parse_gate = asyncio.Semaphore(2)
preload_gate = asyncio.Semaphore(1)  # One heavy local inference task at a time.


class SecurityHeaders(BaseHTTPMiddleware):
    async def dispatch(self,request,call_next):
        if request.method in ('POST','PUT','PATCH','DELETE'):
            if request.headers.get('sec-fetch-site') == 'cross-site':
                return Response('Cross-site modification is not allowed.', status_code=403)
            origin = request.headers.get('origin')
            if origin:
                from urllib.parse import urlparse
                if urlparse(origin).netloc != request.url.netloc:
                    return Response('Cross-origin modification is not allowed.',status_code=403)
            length = request.headers.get('content-length')
            if length and length.isdecimal() and int(length)>config.MAX_UPLOAD+3_000_000:
                return Response('Request is too large.',status_code=413)
        response=await call_next(request)
        if config.ENV=='desktop' or request.url.path.startswith('/api/'):
            response.headers['Cache-Control'] = 'no-store'
        if config.ENV == 'production':
            response.headers['Strict-Transport-Security'] = 'max-age=31536000'
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['Referrer-Policy']='strict-origin-when-cross-origin'
        response.headers['X-Frame-Options']='DENY'
        response.headers['Permissions-Policy']='camera=(), microphone=(self), geolocation=()'
        response.headers['Content-Security-Policy']=(
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            "font-src 'self'; connect-src 'self'; media-src 'self' blob:; "
            "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        return response


app.add_middleware(SecurityHeaders)


@app.exception_handler(CloudError)
@app.exception_handler(LocalSpeechError)
async def cloud_error_handler(request, exc):
    return Response(content=json.dumps({'detail':str(exc)}),status_code=exc.status,media_type='application/json')


def limit(request, category='general', allowed=60, seconds=60):
    user = user_for_request(request)
    key=(user['id'] if user and category not in ('auth','guest') else request.client.host if request.client else 'unknown',category)
    now=time.monotonic()
    if len(rate_buckets)>10000:
        for old in list(rate_buckets):
            if not rate_buckets[old] or now-rate_buckets[old][-1]>3600:
                rate_buckets.pop(old,None)
        if len(rate_buckets)>10000: raise HTTPException(429,'Server is busy. Try again later.')
    b=rate_buckets[key]
    while b and now-b[0]>seconds: b.popleft()
    if len(b)>=allowed: raise HTTPException(429,'Too many requests. Please try again shortly.')
    b.append(now)


class RegisterPayload(BaseModel):
    email: str = Field(min_length=5,max_length=240)
    password: str = Field(min_length=10,max_length=200)
    name: str = Field(min_length=1,max_length=80)


class LoginPayload(BaseModel):
    email: str = Field(max_length=240)
    password: str = Field(max_length=200)


class SettingsPayload(BaseModel):
    narrator: str = Field(default='',max_length=160)
    listening_language: str = Field(default='',max_length=20)
    speed: float = Field(default=1.0,ge=0.5,le=2.5)
    pitch: float = Field(default=0.0,ge=-5,le=5)


class ProgressPayload(BaseModel):
    chapter: int = Field(ge=0)
    segment: int = Field(ge=0)
    seconds: float = Field(default=0.0,ge=0,le=360000,allow_inf_nan=False)
    revision: int | None = Field(default=None,ge=0)


class BookmarkPayload(BaseModel):
    chapter: int = Field(ge=0)
    segment: int = Field(ge=0)
    seconds: float = Field(default=0.0,ge=0,le=360000,allow_inf_nan=False)
    note: str = Field(default='',max_length=1000)


class AudioPayload(BaseModel):
    chapter: int = Field(ge=0)
    segment: int = Field(ge=0)
    voice: str = Field(min_length=1,max_length=160)
    language: str = Field(min_length=2,max_length=20)
    speed: float = Field(default=1,ge=0.5,le=2.5)
    pitch: float = Field(default=0,ge=-5,le=5)


class PreloadPayload(BaseModel):
    end_chapter: int | None = Field(None,strict=True,ge=0,le=2147483647)
    chapter: int | None = Field(default=None,strict=True,ge=0,le=2147483647)
    voice: str = Field(min_length=1,max_length=160)
    language: str = Field(min_length=2,max_length=20)
    speed: float = Field(default=1,ge=0.5,le=2.0)


@app.get('/', response_class=HTMLResponse)
async def home():
    return FileResponse(config.BASE_DIR/'static'/'index.html')


@app.get('/api/health')
async def health():
    return {'status':'ok','version':'2.0.0'}


@app.get('/api/config')
async def public_config():
    return {'cloud_ready':google.ready,'ocr_ready':google.ocr_ready,
            'discover':config.ENV=='desktop',
            'can_uninstall':config.ENV=='desktop' and os.environ.get('VOXLEAF_MANAGED')=='yes',
            'local_tts_ready':local_speech.tts_ready, 'local_stt_ready':local_speech.stt_ready,
            'google_sign_in':config.ENV!='desktop' and bool(os.environ.get('GOOGLE_OAUTH_CLIENT_ID') and os.environ.get('GOOGLE_OAUTH_CLIENT_SECRET')),
            'max_upload_mb':config.MAX_UPLOAD//1024//1024,
            'formats':sorted(config.SUPPORTED_EXTENSIONS),
            'max_tts_chars_per_month':config.MAX_TTS_CHARS,
            'max_translation_chars_per_month':config.MAX_TRANSLATION_CHARS}


@app.get('/api/me')
async def me(request:Request):
    user=require_user(request)
    with connect() as db:
        count=db.execute('SELECT COUNT(*) FROM books WHERE user_id=?',(user['id'],)).fetchone()[0]
        month=datetime.now(timezone.utc).strftime('%Y-%m')
        usage={r['kind']:r['characters'] for r in db.execute('SELECT kind,characters FROM usage WHERE user_id=? AND month=?',(user['id'],month))}
    return {'user':user,'book_count':count,'usage':usage}


@app.post('/api/auth/register')
async def register(payload:RegisterPayload, request:Request, response:Response):
    limit(request,'auth',10,600)
    email=payload.email.strip().lower()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email): raise HTTPException(422,'Enter a valid email address.')
    if len(payload.name.strip())<2: raise HTTPException(422,'Enter your name.')
    user_id=new_id()
    try:
        with connect() as db:
            db.execute('INSERT INTO users (id,email,password_hash,display_name) VALUES (?,?,?,?)',
                       (user_id,email,hash_password(payload.password),payload.name.strip()))
            new_session(db,response,user_id)
    except __import__('sqlite3').IntegrityError:
        raise HTTPException(409,'This email address is already registered.')
    return {'user':{'id':user_id,'email':email,'display_name':payload.name.strip(),'guest':0}}


@app.post('/api/auth/login')
async def login(payload:LoginPayload,request:Request,response:Response):
    limit(request,'auth',10,600)
    with connect() as db:
        row=db.execute('SELECT * FROM users WHERE email=?',(payload.email.strip().lower(),)).fetchone()
        if not row or not row['password_hash'] or not verify_password(payload.password,row['password_hash']):
            raise HTTPException(401,'Invalid email or password.')
        new_session(db,response,row['id'])
        return {'user':{'id':row['id'],'email':row['email'],'display_name':row['display_name'],'guest':row['guest']}}


DEMO_TEXT = '''Every book begins as a small invitation: a door opening on a room you have never visited. You might step through with questions, with excitement, or simply with a quiet moment to spare. But once you enter, the world rearranges itself around a voice.

Listening has its own pace. A sentence has space to breathe. A thought can follow you while you walk, cook, or watch the rain gather at the window. Stories do not have to stay on a page to feel close.

Chapter 2: A thousand little journeys

The first journey is often the shortest. You press play, hear a few words, and discover that a familiar book can sound entirely new. Maybe the narrator speaks slowly and thoughtfully. Maybe you choose another language, learning the shape of words as you listen.

The remarkable thing is how easily an everyday afternoon becomes a place for discovery. The world outside keeps moving, but inside the story time belongs to you.

Chapter 3: What comes next

Here is your reading space. Upload an EPUB, a PDF, or a Word document, choose a voice, and make it your own. If Google Cloud is connected, you can hear its natural-sounding narrators. Otherwise, the voices installed on your device offer a free place to begin.

Keep listening, one chapter at a time.'''


def save_new_book(db, user_id, raw, original_filename, obj:Extracted, ext:str):
    book_id=new_id(); stored=config.DATA_DIR/'uploads'/f'{book_id}{ext}'
    stored.write_bytes(raw)
    try:
        all_chars=sum(len(p) for c in obj.chapters for p in c.paragraphs)
        db.execute('''INSERT INTO books (id,user_id,title,author,original_language,format,file_path,byte_size,chapter_count,char_count)
                      VALUES (?,?,?,?,?,?,?,?,?,?)''',
                   (book_id,user_id,obj.title[:180],obj.author[:180],obj.language[:20],ext,str(stored),len(raw),len(obj.chapters),all_chars))
        for number,chapter in enumerate(obj.chapters):
            c_id=new_id()
            db.execute('INSERT INTO chapters(id,book_id,number,title,char_count) VALUES(?,?,?,?,?)',
                       (c_id,book_id,number,chapter.title[:180],sum(len(p) for p in chapter.paragraphs)))
            for idx,(p_idx,text) in enumerate(segments_for_chapter(chapter)):
                db.execute('INSERT INTO segments(id,chapter_id,number,paragraph_index,text) VALUES(?,?,?,?,?)',
                           (new_id(),c_id,idx,p_idx,text))
        return book_id
    except Exception:
        stored.unlink(missing_ok=True)
        raise


@app.post('/api/auth/guest')
async def guest(request:Request,response:Response):
    if os.environ.get('ENABLE_GUEST','true' if config.ENV!='production' else 'false').lower()!='true':
        raise HTTPException(403,'Guest accounts are disabled. Please register.')
    limit(request,'guest',5,3600)
    user_id=new_id()
    with connect() as db:
        db.execute('INSERT INTO users (id,display_name,guest) VALUES (?,?,1)',(user_id,'Guest reader'))
        sample=DEMO_TEXT.encode('utf-8')
        obj=Extracted('The Art of Listening','VoxLeaf Originals','en',split_plain(DEMO_TEXT,'The Art of Listening'))
        save_new_book(db,user_id,sample,'sample.txt',obj,'.txt')
        new_session(db,response,user_id)
    return {'user':{'id':user_id,'display_name':'Guest reader','guest':1}}


@app.post('/api/auth/logout')
async def logout(request:Request,response:Response):
    from . import bridge
    user=user_for_request(request)
    if user:bridge.active.pop(user['id'],None)
    expire_session(request,response)
    return {'ok':True}


@app.get('/api/auth/google/start')
async def google_auth_start():
    if config.ENV == 'desktop': raise HTTPException(404, 'Google sign-in is unavailable in the desktop app.')
    client_id=os.environ.get('GOOGLE_OAUTH_CLIENT_ID')
    if not client_id or not os.environ.get('GOOGLE_OAUTH_CLIENT_SECRET'):
        raise HTTPException(503,'Google sign-in is not configured.')
    state=secrets.token_urlsafe(32)
    url='https://accounts.google.com/o/oauth2/v2/auth?'+urlencode({
        'client_id':client_id,'redirect_uri':os.environ.get('GOOGLE_OAUTH_REDIRECT_URI','http://localhost:8000/api/auth/google/callback'),
        'response_type':'code','scope':'openid email profile','state':state,'prompt':'select_account'})
    response=RedirectResponse(url)
    response.set_cookie('voxleaf_oauth_state',state,httponly=True,secure=config.COOKIE_SECURE,samesite='lax',max_age=600)
    return response


@app.get('/api/auth/google/callback')
async def google_auth_callback(request:Request,code:str='',state:str='',error:str=''):
    if config.ENV == 'desktop': raise HTTPException(404, 'Google sign-in is unavailable in the desktop app.')
    expected=request.cookies.get('voxleaf_oauth_state')
    if error or not expected or not state or not secrets.compare_digest(expected,state) or not code:
        return RedirectResponse('/?auth_error=Google+sign-in+was+cancelled+or+expired')
    redirect_uri=os.environ.get('GOOGLE_OAUTH_REDIRECT_URI','http://localhost:8000/api/auth/google/callback')
    async with httpx.AsyncClient(timeout=20) as client:
        token_response=await client.post('https://oauth2.googleapis.com/token',data={
            'code':code,'client_id':os.environ.get('GOOGLE_OAUTH_CLIENT_ID'),
            'client_secret':os.environ.get('GOOGLE_OAUTH_CLIENT_SECRET'),
            'redirect_uri':redirect_uri,'grant_type':'authorization_code'})
        if token_response.status_code!=200:
            return RedirectResponse('/?auth_error=Google+token+exchange+failed')
        id_token=token_response.json().get('id_token','')
        identity_response=await client.get('https://oauth2.googleapis.com/tokeninfo',params={'id_token':id_token})
    if identity_response.status_code!=200:
        return RedirectResponse('/?auth_error=Google+identity+verification+failed')
    identity=identity_response.json()
    if identity.get('aud')!=os.environ.get('GOOGLE_OAUTH_CLIENT_ID') or identity.get('email_verified') not in (True,'true'):
        return RedirectResponse('/?auth_error=Google+identity+could+not+be+verified')
    email=identity['email'].lower(); google_sub=identity['sub']
    with connect() as db:
        user=db.execute('SELECT id FROM users WHERE google_sub=? OR email=?',(google_sub,email)).fetchone()
        if user:
            user_id=user['id']
            db.execute('UPDATE users SET google_sub=COALESCE(google_sub,?) WHERE id=?',(google_sub,user_id))
        else:
            user_id=new_id()
            db.execute('INSERT INTO users(id,email,display_name,google_sub) VALUES(?,?,?,?)',
                       (user_id,email,identity.get('name') or email.split('@')[0],google_sub))
        response=RedirectResponse('/')
        new_session(db,response,user_id)
    response.delete_cookie('voxleaf_oauth_state')
    return response


def public_book(row, total_segments=0, completed=0):
    b=dict(row)
    for key in ('file_path','user_id','digest'): b.pop(key,None)
    b['total_segments']=total_segments
    b['progress_percent']=round(completed/total_segments*100) if total_segments else 0
    return b


def count_progress(db,book):
    total=db.execute('SELECT COUNT(*) FROM segments s JOIN chapters c ON c.id=s.chapter_id WHERE c.book_id=?',(book['id'],)).fetchone()[0]
    completed=db.execute('''SELECT COUNT(*) FROM segments s JOIN chapters c ON c.id=s.chapter_id
       WHERE c.book_id=? AND (c.number<? OR (c.number=? AND s.number<?))''',
       (book['id'],book['progress_chapter'],book['progress_chapter'],book['progress_segment'])).fetchone()[0]
    return total,completed


@app.get('/api/books')
async def list_books(request:Request):
    user=require_user(request)
    with connect() as db:
        books=db.execute('SELECT * FROM books WHERE user_id=? AND trashed IS NULL ORDER BY last_opened DESC',(user['id'],)).fetchall()
        return {'books':[public_book(b,*count_progress(db,b)) for b in books]}


def run_document_parser(raw, extension, action, timeout=30):
    options = {}
    executable = sys.executable
    if os.name == 'nt':
        options['creationflags'] = subprocess.CREATE_NO_WINDOW
        if Path(executable).name.lower() == 'pythonw.exe':
            executable = str(Path(executable).with_name('python.exe'))
    return subprocess.run(
        [executable, '-m', 'voxleaf.parse_document', extension, action],
        input=raw, capture_output=True, timeout=timeout, cwd=config.BASE_DIR, **options,
    )


@lru_cache(maxsize=12)
def cached_book_cover(path, extension):
    with path.open('rb') as source:
        raw = source.read(21 * 1024 * 1024 + 1)
    if len(raw) > 21 * 1024 * 1024:
        return None
    result = run_document_parser(raw, extension, '--cover', timeout=20)
    if result.returncode != 0 or not result.stdout.startswith(b'\xff\xd8\xff'):
        return None
    return result.stdout


@app.get('/api/books/{book_id}/cover')
async def get_book_cover(book_id: str, request: Request):
    user = require_user(request)
    with connect() as db:
        book = require_book(db, user['id'], book_id)
    if book['format'] in ('.cbz','.cbr'):return await original(book_id,request,0)
    if book['format'] not in ('.epub', '.pdf'):
        raise HTTPException(404, 'Cover unavailable.')
    try:
        async with parse_gate:
            thumbnail = await asyncio.to_thread(cached_book_cover, Path(book['file_path']), book['format'])
    except (OSError, subprocess.TimeoutExpired):
        thumbnail = None
    if thumbnail is None:
        raise HTTPException(404, 'Cover unavailable.')
    return Response(thumbnail, media_type='image/jpeg', headers={'Cross-Origin-Resource-Policy': 'same-origin'})


@app.post('/api/books',status_code=201)
async def upload_book(request:Request,file:UploadFile=File(...)):
    user=require_user(request)
    limit(request,'upload',60 if config.ENV=='desktop' else 12,3600)
    name=Path(file.filename or 'untitled').name[:240]
    ext=Path(name).suffix.lower()
    if ext not in config.SUPPORTED_EXTENSIONS:
        raise HTTPException(415,f'Unsupported format: {ext or "unknown"}.')
    raw=await file.read(config.MAX_UPLOAD+1)
    if len(raw)>config.MAX_UPLOAD: raise HTTPException(413,'File exceeds the upload size limit.')
    try:
        validate_file_bytes(ext,raw)
    except (ValueError,RuntimeError) as exc: raise HTTPException(422,str(exc))
    with connect() as db:
        stats=db.execute('SELECT COUNT(*),COALESCE(SUM(byte_size),0) FROM books WHERE user_id=?',(user['id'],)).fetchone()
        if stats[0]>=config.MAX_BOOKS: raise HTTPException(403,'Book limit reached. Delete a book to add another.')
        if stats[1]+len(raw)>config.MAX_USER_STORAGE: raise HTTPException(413,'Storage quota reached. Delete books or contact the administrator.')
    try:
        def parse_isolated():
            proc = run_document_parser(raw, ext, name)
            if proc.returncode:
                raise ValueError('Document parser rejected the file.')
            data=json.loads(proc.stdout)
            data['chapters']=[Chapter(**chapter) for chapter in data['chapters']]
            return Extracted(**data)
        async with parse_gate:
            obj=await asyncio.to_thread(parse_isolated)
        if obj.needs_ocr:
            ocr_text=await google.ocr_pdf(raw)
            obj.chapters=split_plain(ocr_text,obj.title)
            obj.language=detect_language(ocr_text)
    except (ValueError,KeyError,IndexError,subprocess.TimeoutExpired,zipfile.BadZipFile, __import__('xml.etree.ElementTree',fromlist=['ParseError']).ParseError) as exc:
        raise HTTPException(422,'Document could not be read. Check the file or export it again.')
    # Length limits hold for both local text and OCR output.
    if not obj.chapters: raise HTTPException(422,'No readable content found.')
    if sum(len(p) for c in obj.chapters for p in c.paragraphs) > MAX_TEXT_CHARS:
        raise HTTPException(413,f'Extracted text is too long ({MAX_TEXT_CHARS:,} character limit).')
    with transaction() as db:
        stats=db.execute('SELECT COUNT(*),COALESCE(SUM(byte_size),0) FROM books WHERE user_id=?',(user['id'],)).fetchone()
        if stats[0]>=config.MAX_BOOKS or stats[1]+len(raw)>config.MAX_USER_STORAGE:
            raise HTTPException(413,'Library quota reached.')
        digest=hashlib.sha256(raw).hexdigest()
        if config.ENV=='desktop' and db.execute('SELECT 1 FROM books WHERE user_id=? AND digest=? AND trashed IS NULL',(user['id'],digest)).fetchone():
            raise HTTPException(409,'This exact file is already in your library.')
        book_id=save_new_book(db,user['id'],raw,name,obj,ext)
        db.execute('UPDATE books SET description=? WHERE id=?',(getattr(obj,'description','')[:3000],book_id))
        db.execute('UPDATE books SET digest=? WHERE id=?',(digest,book_id))
    return {'book_id':book_id,'title':obj.title,'chapters':len(obj.chapters),'language':obj.language}


@app.get('/api/books/{book_id}')
async def get_book(book_id:str,request:Request):
    user=require_user(request)
    with connect() as db:
        book=require_book(db,user['id'],book_id)
        db.execute('UPDATE books SET last_opened=CURRENT_TIMESTAMP WHERE id=?',(book_id,))
        chapters=[dict(c) for c in db.execute('SELECT number,title,char_count FROM chapters WHERE book_id=? ORDER BY number',(book_id,))]
        total,done=count_progress(db,book)
        return {'book':public_book(book,total,done),'chapters':chapters}


@app.get('/api/books/{book_id}/chapters/{number}')
async def get_chapter(book_id:str,number:int,request:Request):
    user=require_user(request)
    with connect() as db:
        book=require_book(db,user['id'],book_id)
        chapter=db.execute('SELECT * FROM chapters WHERE book_id=? AND number=?',(book_id,number)).fetchone()
        if not chapter: raise HTTPException(404,'Chapter not found.')
        segments=[{'number':s['number'],'paragraph_index':s['paragraph_index'],'text':s['text']}
                  for s in db.execute('SELECT * FROM segments WHERE chapter_id=? ORDER BY number',(chapter['id'],))]
        paragraphs=[]
        for s in segments:
            idx=s['paragraph_index']
            while len(paragraphs)<=idx: paragraphs.append('')
            paragraphs[idx]+=(' ' if paragraphs[idx] else '')+s['text']
        return {'chapter':{'number':chapter['number'],'title':chapter['title']},
                'paragraphs':paragraphs,'segments':segments}


@app.patch('/api/books/{book_id}/settings')
async def update_book_settings(book_id:str,payload:SettingsPayload,request:Request):
    user=require_user(request)
    if payload.listening_language and not re.fullmatch('[a-zA-Z]{2,3}(?:-[a-zA-Z]{2,5})?',payload.listening_language):
        raise HTTPException(422,'Invalid language code.')
    with connect() as db:
        require_book(db,user['id'],book_id)
        db.execute('UPDATE books SET narrator=?,listening_language=?,speed=?,pitch=? WHERE id=?',
                   (payload.narrator,payload.listening_language,payload.speed,payload.pitch,book_id))
    return {'ok':True}


@app.put('/api/books/{book_id}/progress')
async def set_progress(book_id:str,payload:ProgressPayload,request:Request):
    user=require_user(request)
    limit(request,'progress',240,60)
    with transaction() as db:
        book=require_book(db,user['id'],book_id)
        chapter=db.execute('SELECT id FROM chapters WHERE book_id=? AND number=?',(book_id,payload.chapter)).fetchone()
        if not chapter: raise HTTPException(422,'Invalid chapter position.')
        count=db.execute('SELECT COUNT(*) FROM segments WHERE chapter_id=?',(chapter['id'],)).fetchone()[0]
        if payload.segment > count: raise HTTPException(422,'Invalid segment position.')
        if payload.revision is not None and payload.revision != book['progress_revision']:
            raise HTTPException(409,'Listening position changed on another device. Reopen the book to continue.')
        db.execute('''UPDATE books SET progress_chapter=?,progress_segment=?,progress_seconds=?,progress_revision=progress_revision+1,last_opened=CURRENT_TIMESTAMP WHERE id=?''',
                   (payload.chapter,payload.segment,payload.seconds,book_id))
        revision=book['progress_revision']+1
    return {'ok':True,'revision':revision}


@app.get('/api/voices')
async def voices(request:Request):
    require_user(request)
    available = await local_speech.voices()
    if google.ready:
        available += await google.voices()
    return {'voices':available,'cloud_ready':google.ready,
            'local_tts_ready':local_speech.tts_ready}


@app.get('/api/local/status')
async def local_status(request:Request):
    require_user(request)
    return local_speech.status


def usage_check(db,user_id,kind,amount,max_amount):
    month=datetime.now(timezone.utc).strftime('%Y-%m')
    row=db.execute('SELECT characters FROM usage WHERE user_id=? AND month=? AND kind=?',(user_id,month,kind)).fetchone()
    if (row[0] if row else 0)+amount>max_amount:
        raise HTTPException(429,f'Monthly {kind} character quota reached. Try again next month.')


def usage_add(db,user_id,kind,amount):
    month=datetime.now(timezone.utc).strftime('%Y-%m')
    db.execute('''INSERT INTO usage(user_id,month,kind,characters) VALUES (?,?,?,?)
                  ON CONFLICT(user_id,month,kind) DO UPDATE SET characters=characters+excluded.characters''',
               (user_id,month,kind,amount))


async def translated_text(db,user,book,text,lang):
    if lang.split('-')[0].lower() == book['original_language'].split('-')[0].lower():
        return text
    key=hashlib.sha256(f"{user['id']}|{book['id']}|{book['original_language']}|{lang}|{text}".encode()).hexdigest()
    row=db.execute('SELECT translated_text FROM translations WHERE cache_key=?',(key,)).fetchone()
    if row: return row[0]
    usage_check(db,user['id'],'translation',len(text),config.MAX_TRANSLATION_CHARS)
    translated=await google.translate(text,lang,book['original_language'])
    db.execute('INSERT OR IGNORE INTO translations(cache_key,user_id,book_id,translated_text) VALUES (?,?,?,?)',(key,user['id'],book['id'],translated))
    usage_add(db,user['id'],'translation',len(text))
    return translated


def audio_cache_key(user_id, book_id, chapter, segment, voice, language, speed, pitch):
    source = f'v2|{user_id}|{book_id}|{chapter}|{segment}|{voice}|{language}|{speed}|{pitch}'
    return hashlib.sha256(source.encode()).hexdigest()


def valid_audio(row):
    try:
        return bool(row and row['byte_size']>0 and Path(row['file_path']).stat().st_size==row['byte_size'])
    except OSError:
        return False


async def cached_audio_for(user_id: str, book_id: str, payload: AudioPayload):
    # Shared generator; returns a disk-cached audio file.
    is_local=payload.voice.startswith('local:')
    if is_local and not local_speech.tts_ready:
        raise LocalSpeechError('Kokoro is not configured. Run setup-offline-ai.ps1.')
    if not is_local and not google.ready:
        raise HTTPException(503,'Google Cloud narration is not configured. Choose a local or device voice instead.')
    with connect() as db:
        book=require_book(db,user_id,book_id)
        seg=db.execute('''SELECT s.text FROM segments s JOIN chapters c ON c.id=s.chapter_id
                      WHERE c.book_id=? AND c.number=? AND s.number=?''',(book_id,payload.chapter,payload.segment)).fetchone()
        if book['format'] in processing.ORIGINAL_AUDIO or book['format'] in ('.cbz','.cbr'):raise HTTPException(422,'Use the original recording or comic reader.')
        if not seg: raise HTTPException(404,'Audio segment not found.')
        text=seg['text']
        settings=studio.recipe(db,book_id) if is_local else {}
    voices_available = await (local_speech.voices() if is_local else google.voices())
    match=next((v for v in voices_available if v['name']==payload.voice),None)
    if not match or payload.language not in match['languages']:
        raise HTTPException(422,'This voice is not available for the chosen language.')
    if is_local:
        if payload.language.split('-')[0].lower() != book['original_language'].split('-')[0].lower():
            raise HTTPException(422,'Local Kokoro does not translate books. Choose the original language, or enable Google Translation.')
        if payload.speed>2.0:
            raise HTTPException(422,'Kokoro supports speeds up to 2.0×.')
        effective_speed=float(payload.speed)
        effective_pitch=0.0
        suffix='.wav'
        mime='audio/wav'
    else:
        effective_speed=1.0 if not match['supports_pitch_and_speed'] else payload.speed
        effective_pitch=0.0 if not match['supports_pitch_and_speed'] else payload.pitch
        suffix='.mp3'
        mime='audio/mpeg'
    key=audio_cache_key(user_id,book_id,payload.chapter,payload.segment,studio.variant(payload.voice,settings),payload.language,effective_speed,effective_pitch)
    # Published files are immutable. A cache hit can play even if another
    # passage is still being synthesized. Recheck misses inside the lock.
    if is_local:
        with connect() as db:
            hit=db.execute('SELECT file_path,byte_size FROM audio_cache WHERE cache_key=? AND user_id=? AND book_id=?',
                           (key,user_id,book_id)).fetchone()
        if valid_audio(hit):
            path=Path(hit['file_path'])
            return path, ('audio/mpeg' if path.suffix=='.mp3' else mime), True
    # Do not evict a lock while waiters exist: queued preloads and playback share it.
    lock=audio_locks.setdefault(user_id,asyncio.Lock())
    async with lock:
        with connect() as db:
            cached=db.execute('SELECT file_path,byte_size FROM audio_cache WHERE cache_key=? AND user_id=?',(key,user_id)).fetchone()
            if valid_audio(cached):
                return Path(cached['file_path']), ('audio/mpeg' if Path(cached['file_path']).suffix=='.mp3' else mime), True
        with connect() as db:
            used=db.execute('SELECT COALESCE(SUM(byte_size),0) FROM audio_cache WHERE user_id=?',(user_id,)).fetchone()[0]
        cap=int(os.environ.get('MAX_USER_AUDIO_MB','8192' if config.ENV=='desktop' else '2048'))*1024*1024
        if used>=cap or shutil.disk_usage(config.DATA_DIR).free<(1024 if config.ENV=='desktop' else 256)*1024*1024:
            raise LocalSpeechError('Audio storage limit reached. Clear cached audio under Listening tools or free disk space.',507)
        if is_local:
            audio=await local_speech.synthesize(text,payload.voice,payload.language,effective_speed,*([settings] if settings else []))
        else:
            with connect() as db:
                text=await translated_text(db,{'id':user_id},book,text,payload.language)
                if len(text.encode('utf-8'))>=4800:
                    raise HTTPException(422,'Translated passage is too long for synthesis.')
                usage_check(db,user_id,'tts',len(text),config.MAX_TTS_CHARS)
            audio=await google.synthesize(text,payload.voice,payload.language,effective_speed,effective_pitch)
        duration=max(0,len(audio)-44)/48000 if is_local else None
        stamp=audio_cache_key(user_id,book_id,-1,-1,studio.variant(payload.voice,settings),payload.language,effective_speed,effective_pitch)
        ticks=json.dumps(getattr(audio,'ticks',[]),separators=(',',':'))
        if is_local and settings.get('compress'):
            audio=await asyncio.to_thread(studio.mp3,audio)
            suffix='.mp3'; mime='audio/mpeg'
        elif is_local and config.ENV!='desktop' and os.environ.get('AUDIO_COMPRESSION','wav')=='mp3' and shutil.which('ffmpeg'):
            def compress():
                proc=subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-i','pipe:0','-f','mp3','-b:a','64k','pipe:1'], input=audio,capture_output=True,timeout=60)
                if proc.returncode: raise LocalSpeechError('Audio compression failed.')
                return proc.stdout
            audio=await asyncio.to_thread(compress)
            suffix='.mp3'; mime='audio/mpeg'
        if used+len(audio)>cap:
            raise LocalSpeechError('Audio storage quota reached.',507)
        path=config.DATA_DIR/'audio'/f'{key}{suffix}'
        # Complete the disk write before registering the audio in SQLite.
        tmp=path.with_suffix('.partial')
        tmp.write_bytes(audio)
        tmp.replace(path)
        with transaction() as db:
            try:
                require_book(db,user_id,book_id)
            except HTTPException:
                path.unlink(missing_ok=True)
                raise
            db.execute('INSERT OR REPLACE INTO audio_cache (cache_key,user_id,book_id,file_path,byte_size,chapter,ticks,duration,variant) VALUES (?,?,?,?,?,?,?,?,?)',
                       (key,user_id,book_id,str(path),len(audio),payload.chapter,ticks,duration,stamp))
            if not is_local: usage_add(db,user_id,'tts',len(text))
        return path,mime,False


@app.post('/api/books/{book_id}/audio')
async def generate_audio(book_id:str,payload:AudioPayload,request:Request):
    user=require_user(request)
    limit(request,'tts',400 if config.ENV=='desktop' else 100,60)
    path,mime,_=await cached_audio_for(user['id'],book_id,payload)
    with connect() as db:
        row=db.execute('SELECT ticks FROM audio_cache WHERE user_id=? AND cache_key=?',(user['id'],path.stem)).fetchone()
    ticks=row[0] if row and row[0] and len(row[0])<6500 else '[]'
    return FileResponse(path,media_type=mime,headers={'Cache-Control':'private, max-age=3600','X-Word-Times':ticks})


@app.get('/api/books/{book_id}/preload')
async def preload_status(book_id:str,request:Request):
    user=require_user(request)
    with connect() as db:
        require_book(db,user['id'],book_id)
        row=db.execute('SELECT chapter,end_chapter,voice,language,speed,status,total,completed,bytes_generated,error,updated_at FROM preload_jobs WHERE book_id=? AND user_id=?',(book_id,user['id'])).fetchone()
    return {'job':dict(row) if row else None}


def write_preload(book_id, **fields):
    allowed={'status','completed','bytes_generated','error'}
    assert fields and fields.keys()<=allowed
    assignments=','.join(f'{k}=?' for k in fields)
    with connect() as db:
        db.execute(f"UPDATE preload_jobs SET {assignments},updated_at=CURRENT_TIMESTAMP WHERE book_id=? AND status NOT IN ('cancelled','paused')",(*fields.values(),book_id))


def prepared_passages(db, user_id, book_id, rows, voice, language, speed):
    """Look up a bounded batch of exact matches without invoking the synthesizer."""
    voice=studio.variant(voice,studio.recipe(db,book_id))
    keys={audio_cache_key(user_id,book_id,ch,seg,voice,language,float(speed),0.0):(ch,seg)
          for ch,seg in rows}
    if not keys:
        return set()
    placeholders=','.join('?' for _ in keys)
    hits=db.execute(f"""SELECT cache_key,file_path,byte_size FROM audio_cache
                        WHERE user_id=? AND book_id=? AND cache_key IN ({placeholders})""",
                    (user_id,book_id,*keys))
    found=set()
    for hit in hits:
        if valid_audio(hit):
            found.add(keys[hit['cache_key']])
    return found


async def run_preload(user_id, book_id, voice, language, speed, target=None, end=None):
    # Cached chapters survive interruptions.
    try:
        async with preload_gate:
            with connect() as db:
                rows=[(r['chapter'],r['segment']) for r in db.execute('''
                    SELECT c.number AS chapter, s.number AS segment
                    FROM segments s JOIN chapters c ON c.id=s.chapter_id
                    WHERE c.book_id=? AND (? IS NULL OR c.number BETWEEN ? AND ?) ORDER BY c.number,s.number''',(book_id,target,target,end if end is not None else target))]
            if not rows: raise LocalSpeechError('No passages available for preparation.')
            with connect() as db:
                pending=db.execute('SELECT status FROM preload_jobs WHERE book_id=? AND user_id=?',(book_id,user_id)).fetchone()
            if not pending or pending['status'] in ('cancelled','paused'): return
            write_preload(book_id,status='running')
            completed=0
            generated=0
            for index,(chapter,segment) in enumerate(rows):
                if index%128==0:
                    await asyncio.sleep(0)
                    with connect() as db:
                        job=db.execute('SELECT status FROM preload_jobs WHERE book_id=? AND user_id=?',(book_id,user_id)).fetchone()
                        if not job or job['status'] in ('cancelled','paused'): return
                        ready=prepared_passages(db,user_id,book_id,rows[index:index+128],voice,language,speed)
                    completed+=len(ready)
                    if ready: write_preload(book_id,completed=completed)
                if (chapter,segment) in ready:continue
                with connect() as control:
                    if battery_blocked(control,user_id) or control.execute("SELECT 1 FROM preload_jobs WHERE status='queued' AND priority>(SELECT priority FROM preload_jobs WHERE book_id=?) AND user_id=? LIMIT 1",(book_id,user_id)).fetchone():
                        write_preload(book_id,status='queued')
                        return
                with connect() as db:
                    job=db.execute('SELECT status FROM preload_jobs WHERE book_id=? AND user_id=?',(book_id,user_id)).fetchone()
                if not job or job['status'] in ('cancelled','paused'): return
                with connect() as db:
                    used=db.execute('SELECT COALESCE(SUM(byte_size),0) FROM audio_cache WHERE book_id=? AND user_id=?',(book_id,user_id)).fetchone()[0]
                max_bytes=int(os.environ.get('MAX_PRELOAD_AUDIO_MB','8192' if config.ENV=='desktop' else '4096'))*1024*1024
                if used>=max_bytes:
                    raise LocalSpeechError('Cached audio has reached the configured per-book limit. Increase MAX_PRELOAD_AUDIO_MB to prepare more.')
                if shutil.disk_usage(config.DATA_DIR).free < 256*1024*1024:
                    raise LocalSpeechError('Less than 256 MB disk space remains. Free up space before continuing.')
                payload=AudioPayload(chapter=chapter,segment=segment,voice=voice,language=language,speed=speed)
                path,_,cached=await cached_audio_for(user_id,book_id,payload)
                completed+=1
                if not cached: generated+=path.stat().st_size
                write_preload(book_id,completed=completed,bytes_generated=generated)
            write_preload(book_id,status='complete',error='')
    except asyncio.CancelledError:
        with connect() as db:
            db.execute("UPDATE preload_jobs SET status='queued' WHERE book_id=? AND status='running'",(book_id,))
        raise
    except Exception as exc:
        log.exception('Book preload failed for %s',book_id)
        # Never surface system paths or underlying service secrets to the UI.
        message=str(exc) if isinstance(exc,(HTTPException,LocalSpeechError)) else 'Audio generation failed; see server logs.'
        if isinstance(exc,HTTPException): message=str(exc.detail)
        write_preload(book_id,status='failed',error=message[:250])
    finally:
        preload_tasks.pop(book_id,None)


@app.post('/api/books/{book_id}/preload',status_code=202)
async def start_preload(book_id:str,payload:PreloadPayload,request:Request):
    user=require_user(request)
    if payload.end_chapter is not None and (payload.chapter is None or payload.end_chapter<payload.chapter):
        raise HTTPException(422,'Invalid chapter range.')
    if payload.chapter is None:
        limit(request,'preload',6,3600)
    else:
        limit(request,'preload-chapter',60,3600)
    with connect() as db: require_book(db,user['id'],book_id)
    previous=preload_tasks.get(book_id)
    if previous and not previous.done():
        raise HTTPException(409,'A previous preloading job is still stopping or running.')
    if not payload.voice.startswith('local:'):
        raise HTTPException(422,'Choose a local Kokoro voice to prepare audio.')
    if not local_speech.tts_ready:
        raise HTTPException(503,'Install Kokoro before preparing audio.')
    voices=await local_speech.voices()
    local_speech.validate_voice(payload.voice,payload.language,voices)
    with transaction() as db:
        book=require_book(db,user['id'],book_id)
        active=db.execute("SELECT COUNT(*) FROM preload_jobs WHERE user_id=? AND status IN ('queued','running')",(user['id'],)).fetchone()[0]
        if active>=(12 if config.ENV=='desktop' else 2): raise HTTPException(429,'Preparation queue full.')
        if payload.language.split('-')[0].lower()!=book['original_language'].split('-')[0].lower():
            raise HTTPException(422,'Free Kokoro does not translate book text.')
        count=db.execute('''SELECT COUNT(*) FROM segments s JOIN chapters c ON c.id=s.chapter_id
                            WHERE c.book_id=? AND (? IS NULL OR c.number BETWEEN ? AND ?)''',
                         (book_id,payload.chapter,payload.chapter,payload.end_chapter if payload.end_chapter is not None else payload.chapter)).fetchone()[0]
        if not count: raise HTTPException(404,'No passages found for this selection.')
        old=db.execute('SELECT status FROM preload_jobs WHERE book_id=?',(book_id,)).fetchone()
        if old and old['status'] in ('queued','running'):
            raise HTTPException(409,'This book is already being prepared.')
        db.execute('''INSERT INTO preload_jobs(book_id,user_id,voice,language,speed,status,total,chapter,end_chapter)
                      VALUES(?,?,?,?,?,'queued',?,?,?) ON CONFLICT(book_id) DO UPDATE SET
                      chapter=excluded.chapter,end_chapter=excluded.end_chapter,
                      voice=excluded.voice,language=excluded.language,speed=excluded.speed,
                      status='queued',total=excluded.total,completed=0,bytes_generated=0,error='',updated_at=CURRENT_TIMESTAMP''',
                   (book_id,user['id'],payload.voice,payload.language,payload.speed,count,payload.chapter,payload.end_chapter))
    event=wakeups.get(asyncio.get_running_loop())
    if event is not None: event.set()
    return {'ok':True,'total':count,'message':'Preparing free local audiobook audio in the background.'}


@app.post('/api/books/{book_id}/preload/cancel')
async def cancel_preload(book_id:str,request:Request):
    user=require_user(request)
    with connect() as db:
        require_book(db,user['id'],book_id)
        db.execute("UPDATE preload_jobs SET status='cancelled', updated_at=CURRENT_TIMESTAMP WHERE book_id=? AND user_id=? AND status IN ('queued','running')",(book_id,user['id']))
    return {'ok':True}


class VoicePreviewPayload(BaseModel):
    voice: str = Field(min_length=1,max_length=160)
    language: str = Field(min_length=2,max_length=20)


@app.post('/api/voice-preview')
async def voice_preview(payload:VoicePreviewPayload,request:Request):
    user=require_user(request)
    limit(request,'preview',12,60)
    sample='Every story deserves to be heard. Welcome to VoxLeaf, your personal audiobook library.'
    if payload.voice.startswith('local:'):
        local_speech.validate_voice(payload.voice,payload.language,await local_speech.voices())
        sound=await local_speech.synthesize(sample,payload.voice,payload.language)
        return Response(sound,media_type='audio/wav',headers={'Cache-Control':'private, no-store'})
    if not google.ready:
        raise HTTPException(503,'Google Cloud is not configured. Select a local or device voice.')
    available=await google.voices()
    if not any(v['name']==payload.voice and payload.language in v['languages'] for v in available):
        raise HTTPException(422,'Select an available Google Cloud voice and language.')
    with connect() as db:
        usage_check(db,user['id'],'tts',len(sample),config.MAX_TTS_CHARS)
        sound=await google.synthesize(sample,payload.voice,payload.language)
        usage_add(db,user['id'],'tts',len(sample))
    return Response(sound,media_type='audio/mpeg',headers={'Cache-Control':'private, no-store'})


@app.get('/api/books/{book_id}/search')
def search_book(
    book_id: str, request: Request,
    q: str = Query(max_length=1000), offset: int = Query(default=0, ge=0, le=MAX_TEXT_CHARS),
):
    user = require_user(request)
    query = ' '.join(q.split())
    results = []
    page_size = 30
    with connect() as db:
        require_book(db, user['id'], book_id)
        if not query:
            return {'results': results, 'next_offset': None}
        pattern = re.compile(re.escape(query), re.IGNORECASE)
        rows = db.execute(
            """SELECT c.number chapter,c.title,s.number segment,s.text
               FROM chapters c JOIN segments s ON s.chapter_id=c.id
               WHERE c.book_id=? ORDER BY c.number,s.number""",
            (book_id,),
        )
        skipped = 0
        for (chapter, title), segments in groupby(rows, key=lambda row: (row['chapter'], row['title'])):
            numbers, starts, chunks = [], [], []
            position = 0
            for segment in segments:
                numbers.append(segment['segment'])
                starts.append(position)
                chunk = ' '.join(segment['text'].split())
                chunks.append(chunk)
                position += len(chunk) + 1
            text = ' '.join(chunks)
            for match in pattern.finditer(text):
                if skipped < offset:
                    skipped += 1
                    continue
                if len(results) == page_size:
                    return {'results': results, 'next_offset': offset + page_size}
                start, end = match.span()
                segment = numbers[bisect_right(starts, start) - 1]
                left, right = max(0, start - 75), min(len(text), end + 95)
                before = ('…' if left else '') + text[left:start]
                after = text[end:right] + ('…' if right < len(text) else '')
                results.append({'chapter': chapter, 'title': title, 'segment': segment,
                                'before': before, 'match': match[0], 'after': after,
                                'text': before + match[0] + after})
    return {'results': results, 'next_offset': None}


@app.post('/api/speech/recognize')
async def speech_recognize(request:Request,file:UploadFile=File(...),engine:str='local'):
    require_user(request)
    limit(request,'stt',12,60)
    if engine not in ('local','google'):
        raise HTTPException(422,'Unknown speech recognition engine.')
    raw=await file.read(2_000_001)
    if len(raw)>2_000_000: raise HTTPException(413,'Voice clip exceeds 2 MB.')
    mime=file.content_type or ''
    if 'webm' in mime:
        encoding='WEBM_OPUS'
    elif 'ogg' in mime:
        encoding='OGG_OPUS'
    elif engine=='local' and ('mp4' in mime or 'wav' in mime):
        encoding=''
    else: raise HTTPException(415,'Unsupported microphone recording format.')
    if engine=='local':
        if not local_speech.stt_ready:
            raise LocalSpeechError('Whisper is not installed. Run setup-offline-ai.ps1; no audio was sent to Google.')
        text=await local_speech.recognize(raw)
    else:
        if not google.ready:
            raise HTTPException(503,'Google Cloud speech recognition is not configured.')
        text=await google.recognize(raw,encoding=encoding)
    return {'transcript':text,'engine':engine}


@app.post('/api/books/{book_id}/progress-beacon')
async def progress_beacon(book_id:str,payload:ProgressPayload,request:Request):
    return await set_progress(book_id,payload,request)


@app.get('/api/books/{book_id}/bookmarks')
async def get_bookmarks(book_id:str,request:Request):
    user=require_user(request)
    with connect() as db:
        require_book(db,user['id'],book_id)
        rows=db.execute('SELECT id,chapter,segment,seconds,note,created_at,narrator,listening_language,speed,pitch FROM bookmarks WHERE user_id=? AND book_id=? ORDER BY created_at DESC',(user['id'],book_id)).fetchall()
        return {'bookmarks':[dict(r) for r in rows]}


@app.post('/api/books/{book_id}/bookmarks',status_code=201)
async def add_bookmark(book_id:str,payload:BookmarkPayload,request:Request):
    user=require_user(request)
    limit(request,'bookmark',60,60)
    with connect() as db:
        book=require_book(db,user['id'],book_id)
        if db.execute('SELECT COUNT(*) FROM bookmarks WHERE user_id=?',(user['id'],)).fetchone()[0]>=5000:
            raise HTTPException(413,'Bookmark limit reached.')
        chapter=db.execute('SELECT id FROM chapters WHERE book_id=? AND number=?',(book_id,payload.chapter)).fetchone()
        if not chapter: raise HTTPException(422,'Chapter not found.')
        count=db.execute('SELECT COUNT(*) FROM segments WHERE chapter_id=?',(chapter['id'],)).fetchone()[0]
        if payload.segment>=count: raise HTTPException(422,'Passage not found.')
        ident=new_id()
        db.execute('INSERT INTO bookmarks(id,user_id,book_id,chapter,segment,seconds,note,narrator,listening_language,speed,pitch) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                   (ident,user['id'],book_id,payload.chapter,payload.segment,payload.seconds,payload.note,book['narrator'],book['listening_language'],book['speed'],book['pitch']))
    return {'id':ident}


@app.delete('/api/books/{book_id}/bookmarks/{bookmark_id}')
async def delete_bookmark(book_id:str,bookmark_id:str,request:Request):
    user=require_user(request)
    with connect() as db:
        require_book(db,user['id'],book_id)
        db.execute('DELETE FROM bookmarks WHERE id=? AND book_id=? AND user_id=?',(bookmark_id,book_id,user['id']))
    return {'ok':True}


def delete_book_files(db,book_id,user_id):
    from . import bridge
    if bridge.active.get(user_id,{}).get('book')==book_id:bridge.active.pop(user_id,None)
    book=db.execute('SELECT * FROM books WHERE id=? AND user_id=?',(book_id,user_id)).fetchone()
    if not book:raise HTTPException(404)
    cached=db.execute('SELECT file_path FROM audio_cache WHERE book_id=? AND user_id=?',(book_id,user_id)).fetchall()
    db.execute('DELETE FROM books WHERE id=? AND user_id=?',(book_id,user_id))
    for row in cached:
        Path(row['file_path']).unlink(missing_ok=True)
    Path(book['file_path']).unlink(missing_ok=True)


@app.delete('/api/books/{book_id}')
async def delete_book(book_id:str,request:Request):
    user=require_user(request)
    with transaction() as db:
        delete_book_files(db,book_id,user['id'])
    return {'ok':True}


@app.delete('/api/account')
async def delete_account(request:Request,response:Response):
    user=require_user(request)
    with transaction() as db:
        books=db.execute('SELECT id FROM books WHERE user_id=?',(user['id'],)).fetchall()
        for b in books: delete_book_files(db,b['id'],user['id'])
        db.execute('DELETE FROM users WHERE id=?',(user['id'],))
    response.delete_cookie(COOKIE_NAME,path='/',httponly=True,secure=config.COOKIE_SECURE,samesite='lax')
    return {'ok':True}


@app.get('/api/books/{book_id}/studio')
async def studio_data(book_id:str,request:Request):
    uid=require_user(request)['id']
    with connect() as db:
        require_book(db,uid,book_id)
        sizes=db.execute('SELECT book_id,sum(byte_size) as size FROM audio_cache WHERE user_id=? GROUP BY book_id',(uid,))
        jobs=db.execute("SELECT book_id,chapter,end_chapter,status,total,completed,error FROM preload_jobs WHERE user_id=? ORDER BY updated_at",(uid,))
        return dict(recipe=studio.recipe(db,book_id),sizes=dict(sizes),jobs=list(map(dict,jobs)),
                    free=shutil.disk_usage(config.DATA_DIR).free,desktop=config.ENV=='desktop')

class Sound(studio.Recipe):
    voice:str=Field(max_length=70)
    language:str=Field(max_length=16)
    preview:bool=False

@app.post('/api/books/{book_id}/studio')
async def apply_studio(book_id:str,payload:Sound,request:Request):
    uid=require_user(request)['id']
    with connect() as db: require_book(db,uid,book_id)
    if any(not k.strip() or not v.strip() or len(k)>64 or len(v)>100 for k,v in [*payload.cast.items(),*payload.lexicon.items()]):
        raise HTTPException(422,'Use short, nonempty names and pronunciations.')
    voices=await local_speech.voices()
    for v in [payload.voice,*payload.cast.values(),*([payload.second] if payload.second else [])]:
        local_speech.validate_voice(v,payload.language,voices)
    r=payload.model_dump(exclude_defaults=True,exclude={'voice','language','preview'})
    if payload.power=='GPU':
        import onnxruntime as ort
        ort.disable_telemetry_events()
        if not set(ort.get_available_providers()) & {'DmlExecutionProvider','CUDAExecutionProvider'}:
            raise HTTPException(422,'This ONNX installation only supports CPU narration. Choose Balanced or Turbo.')
    if payload.preview:
        limit(request,'tts',400 if config.ENV=='desktop' else 100,60)
        audio=await local_speech.synthesize('The sky was turning gold. “What happens next?” she asked.',payload.voice,payload.language,1,r)
        return Response(audio,media_type='audio/wav')
    with transaction() as db:
        require_book(db,uid,book_id)
        if db.execute("SELECT 1 FROM preload_jobs WHERE book_id=? AND status IN ('queued','running')",(book_id,)).fetchone():
            raise HTTPException(409,'Pause preparation before changing narration.')
        previous=studio.recipe(db,book_id)
        if studio.variant('',previous)!=studio.variant('',r):
            db.execute("DELETE FROM preload_jobs WHERE book_id=?",(book_id,))
        db.execute('INSERT OR REPLACE INTO recipes VALUES(?,?)',(book_id,json.dumps(r)))
    return {'ok':True}

@app.delete('/api/books/{book_id}/cache')
async def remove_audio(book_id:str,request:Request,before:int|None=None):
    uid=require_user(request)['id']
    async with audio_locks.setdefault(uid,asyncio.Lock()):
        with transaction() as db:
            require_book(db,uid,book_id)
            args=(uid,book_id,before,before)
            clause=' WHERE user_id=? AND book_id=? AND (? IS NULL OR chapter<?)'
            paths=list(db.execute('SELECT file_path FROM audio_cache'+clause,args))
            db.execute('DELETE FROM audio_cache'+clause,args)
            db.execute("UPDATE preload_jobs SET status='cancelled' WHERE book_id=?",(book_id,))
        for p, in paths:Path(p).unlink(missing_ok=True)
    return {'removed':len(paths)}

class Metadata(BaseModel):
    title:str=Field(min_length=1,max_length=240)
    author:str=Field(max_length=240)

@app.put('/api/books/{book_id}/metadata')
async def metadata(book_id:str,payload:Metadata,request:Request):
    with transaction() as db:
        require_book(db,require_user(request)['id'],book_id)
        db.execute('UPDATE books SET title=?,author=? WHERE id=?',(payload.title,payload.author,book_id))
    return {'ok':True}

@app.post('/api/books/{book_id}/export')
async def export_chapter(book_id:str,payload:AudioPayload,request:Request,phone:bool=False,whole:bool=False):
    from starlette.background import BackgroundTask
    import tempfile
    uid=require_user(request)['id']
    limit(request,'export',20,600)
    if not payload.voice.startswith('local:'):raise HTTPException(422,'Choose Kokoro.')
    with connect() as db:
        book=require_book(db,uid,book_id)
        voice=studio.variant(payload.voice,studio.recipe(db,book_id))
        if whole and phone:raise HTTPException(422)
        parts=list(db.execute('SELECT c.number,c.title,s.number FROM segments s JOIN chapters c ON c.id=s.chapter_id WHERE c.book_id=? AND (? OR c.number=?) ORDER BY c.number,s.number',(book_id,whole,payload.chapter)))
        groups={}
        files=[]
        for ch,name,i in parts:
            key=audio_cache_key(uid,book_id,ch,i,voice,payload.language,float(payload.speed),0.)
            hit=db.execute('SELECT file_path,byte_size FROM audio_cache WHERE user_id=? AND book_id=? AND cache_key=?',(uid,book_id,key)).fetchone()
            if not valid_audio(hit):raise HTTPException(409,'Prepare this chapter with the selected voice and speed first.')
            files.append(Path(hit[0]))
            groups.setdefault(ch,(name,[]))[1].append(files[-1])
        if not files or (not whole and sum(p.stat().st_size for p in files)>512*1024**2):raise HTTPException(422,'Select a prepared chapter up to 512 MB.')
        if phone:
            if config.ENV!='desktop':raise HTTPException(403)
            from . import bridge
            marks=[dict(x) for x in db.execute('SELECT segment,seconds,note FROM bookmarks WHERE user_id=? AND book_id=? AND chapter=? ORDER BY created_at DESC LIMIT 100',(uid,book_id,payload.chapter))]
            meta=dict(id=book_id,title=book['title'],chapter=payload.chapter,count=len(files),marks=marks,variant=voice,speed=payload.speed)
            if book['progress_chapter']==payload.chapter:meta.update(segment=book['progress_segment'],seconds=book['progress_seconds'])
            try:return bridge.start(uid,book_id,meta,files)
            except (OSError,ValueError):raise HTTPException(409,'Connect to a private home network first.')
    with tempfile.NamedTemporaryFile(suffix='.mp3',delete=False,dir=config.DATA_DIR) as temp:path=Path(temp.name)
    try:
        if whole:
            await asyncio.to_thread(studio.audiobook,list(groups.values()),str(path),book['title'])
            return FileResponse(path,media_type='audio/mp4',filename='book.m4b',background=BackgroundTask(path.unlink,missing_ok=True))
        await asyncio.to_thread(studio.encode,files,str(path))
        return FileResponse(path,media_type='audio/mpeg',filename='chapter.mp3',background=BackgroundTask(path.unlink,missing_ok=True))
    except BaseException:
        path.unlink(missing_ok=True)
        raise

@app.post('/api/books/{book_id}/phone')
async def phone_result(book_id:str,request:Request,stop:bool=False):
    from . import bridge
    uid=require_user(request)['id']
    with connect() as db: require_book(db,uid,book_id)
    s=bridge.active.get(uid)
    if not s or s['book']!=book_id:raise HTTPException(404,'Start chapter sharing first.')
    result=s['result']
    if stop or result:bridge.active.pop(uid,None)
    if stop or not result:return {'ready':False}
    return {'ready':True,'chapter':s['meta']['chapter'],'position':result}

@app.get('/api/books/{book_id}/original')
async def original(book_id:str,request:Request,page:int=Query(0,ge=0)):
    uid=require_user(request)['id']
    with connect() as db:book=require_book(db,uid,book_id)
    ext=book['format']
    if ext in processing.ORIGINAL_AUDIO:
        return FileResponse(book['file_path'],media_type=processing.ORIGINAL_AUDIO[ext],headers={'Cache-Control':'private, no-store'})
    if ext not in ('.cbz','.cbr') or page>=book['chapter_count']:raise HTTPException(404)
    async with parse_gate:
        raw=await asyncio.to_thread(Path(book['file_path']).read_bytes)
        proc=await asyncio.to_thread(run_document_parser,raw,ext,f'--image={page}')
    if proc.returncode or not proc.stdout.startswith(b'\xff\xd8'):raise HTTPException(422,'Cannot display this page.')
    return Response(proc.stdout,media_type='image/jpeg',headers={'Cache-Control':'private, no-store'})

class QueueChange(BaseModel):
    action:Literal['pause','resume','up','down','first','pause-all','resume-all','battery-on','battery-off']
    book:str=''

@app.get('/api/desk')
def dashboard(request:Request):
    uid=require_user(request)['id']
    with connect() as db:
        jobs=db.execute("""SELECT p.*,b.title FROM preload_jobs p JOIN books b ON b.id=p.book_id
        WHERE p.user_id=? AND b.trashed IS NULL ORDER BY p.priority DESC,p.updated_at,p.book_id""",(uid,))
        return dict(jobs=list(map(dict,jobs)),battery=bool(db.execute('SELECT 1 FROM battery_pause WHERE uid=?',(uid,)).fetchone()),
                    resources=comfort.resources(local_speech) if config.ENV=='desktop' else {},
                    trash=[dict(r) for r in db.execute("SELECT id,title,datetime(trashed,'+30 days') AS expiry FROM books WHERE user_id=? AND trashed IS NOT NULL",(uid,))],
                    desktop=config.ENV=='desktop')

@app.post('/api/desk')
async def manage_queue(payload:QueueChange,request:Request):
    uid=require_user(request)['id']
    act=payload.action
    with transaction() as db:
        if act.startswith('battery'):
            db.execute('INSERT OR IGNORE INTO battery_pause VALUES(?)' if act=='battery-on' else 'DELETE FROM battery_pause WHERE uid=?',(uid,))
        elif act.endswith('-all') or act in ('pause','resume'):
            resume=act.startswith('resume')
            sql="UPDATE preload_jobs SET status='queued',error='' WHERE user_id=? AND status='paused'" if resume else "UPDATE preload_jobs SET status='paused' WHERE user_id=? AND status IN ('running','queued')"
            db.execute(sql if act.endswith('-all') else sql+' AND book_id=?',(uid,) if act.endswith('-all') else (uid,payload.book))
        else:
            ids=[r[0] for r in db.execute("SELECT book_id FROM preload_jobs WHERE user_id=? AND status IN ('running','queued','paused') ORDER BY priority DESC,updated_at,book_id",(uid,))]
            if payload.book in ids:
                i=ids.index(payload.book)
                n=0 if act=='first' else max(0,i-1) if act=='up' else min(len(ids)-1,i+1)
                ids.insert(n,ids.pop(i))
                for position,bid in enumerate(ids):db.execute('UPDATE preload_jobs SET priority=? WHERE book_id=? AND user_id=?',(len(ids)-position,bid,uid))
    event=wakeups.get(asyncio.get_running_loop())
    if event:event.set()
    return {'ok':True}

@app.post('/api/books/{book_id}/bin')
async def recycle(book_id:str,request:Request,restore:bool=False):
    from . import bridge
    uid=require_user(request)['id']
    with transaction() as db:
        if restore:
            if not db.execute("UPDATE books SET trashed=NULL WHERE id=? AND user_id=? AND trashed>datetime('now','-30 days')",(book_id,uid)).rowcount:raise HTTPException(404)
        else:
            require_book(db,uid,book_id)
            db.execute("UPDATE books SET trashed=CURRENT_TIMESTAMP WHERE id=?",(book_id,))
            db.execute("UPDATE preload_jobs SET status='cancelled' WHERE book_id=? AND status IN ('running','queued','paused')",(book_id,))
            if bridge.active.get(uid,{}).get('book')==book_id:bridge.active.pop(uid,None)
    return {'ok':True}

@app.get('/api/books/{book_id}/recap')
def recap(book_id:str,request:Request,chapter:int=Query(ge=0),segment:int=Query(ge=0)):
    uid=require_user(request)['id']
    limit(request,'recap',12,60)
    with connect() as db:
        require_book(db,uid,book_id)
        rows=db.execute("""SELECT c.number AS chapter,s.text FROM chapters c JOIN segments s ON s.chapter_id=c.id
          WHERE c.book_id=? AND (c.number<? OR (c.number=? AND s.number<?)) ORDER BY c.number DESC,s.number DESC LIMIT 4000""",
          (book_id,chapter,chapter,segment)).fetchall()
    return comfort.insights(reversed(rows))

@app.post('/api/books/{book_id}/timeline')
def timeline(book_id:str,payload:AudioPayload,request:Request):
    uid=require_user(request)['id']
    with connect() as db:
        require_book(db,uid,book_id)
        voice=studio.variant(payload.voice,studio.recipe(db,book_id))
        stamp=audio_cache_key(uid,book_id,-1,-1,voice,payload.language,float(payload.speed),0.0)
        totals=dict(db.execute('SELECT c.number,count(*) FROM chapters c JOIN segments s ON s.chapter_id=c.id WHERE c.book_id=? GROUP BY c.number',(book_id,)))
        counts=dict(db.execute('SELECT chapter,count(*) FROM audio_cache WHERE user_id=? AND book_id=? AND variant=? GROUP BY chapter',(uid,book_id,stamp)))
        hits={}
        for i in range(0,totals.get(payload.chapter,0),200):
            keys={audio_cache_key(uid,book_id,payload.chapter,j,voice,payload.language,float(payload.speed),0.0):j for j in range(i,min(i+200,totals[payload.chapter]))}
            marks=','.join('?' for _ in keys)
            for row in db.execute(f'SELECT cache_key,byte_size,file_path,duration FROM audio_cache WHERE user_id=? AND book_id=? AND cache_key IN ({marks})',(uid,book_id,*keys)):
                if valid_audio(row):
                    hits[keys[row[0]]]=row['duration'] or row['byte_size']/(8000 if row['file_path'].endswith('.mp3') else 48000)
        counts[payload.chapter]=len(hits)
    return dict(times=hits,ready=[k for k,v in totals.items() if counts.get(k)==v],partial=[k for k,v in counts.items() if 0<v<totals.get(k,0)])

def purge_bin():
    with transaction() as db:
        for bid,uid in db.execute("SELECT id,user_id FROM books WHERE trashed<=datetime('now','-30 days')").fetchall():
            delete_book_files(db,bid,uid)

def battery_blocked(db,uid):
    if not comfort.psutil or not db.execute('SELECT 1 FROM battery_pause WHERE uid=?',(uid,)).fetchone():return False
    try:
        battery=comfort.psutil.sensors_battery()
        return bool(battery and not battery.power_plugged)
    except (AttributeError,OSError):return False


from . import discover

def discovery_user(request):
    if config.ENV!='desktop':raise HTTPException(404,'Desktop feature.')
    return require_user(request)['id']

@app.get('/api/discover')
async def catalogue(request:Request,source:Literal['open','gut','local'],q:str=Query('',max_length=150),topic:str=Query('',max_length=50),lang:str=Query('',max_length=3),order:str=Query('',max_length=12),page:int=Query(1,ge=1,le=40)):
    discovery_user(request)
    limit(request,'catalogue',45,60)
    return await discover.search(source,q,topic,lang,order,page)

@app.get('/api/discover/info/{work}')
async def work_detail(request:Request,work:str):
    discovery_user(request)
    limit(request,'catalogue',45,60)
    if not re.fullmatch('OL[0-9]{1,12}W',work):raise HTTPException(404)
    try:
        desc=json.loads(await discover.fetch('https://openlibrary.org/works/'+work+'.json',2000000)).get('description','')
        return {'summary':discover.clean(desc.get('value') if isinstance(desc,dict) else desc,1600)}
    except (ValueError,AttributeError):raise HTTPException(502,'No description.')

# A small shared cache only holds public cover bytes, never reading history.
_discovery_covers={}
@app.get('/api/discover/cover/{key}')
async def discovery_cover(request:Request,key:str):
    discovery_user(request)
    if key in _discovery_covers:return Response(_discovery_covers[key],media_type='image/jpeg')
    limit(request,'covers',120,60)
    if re.fullmatch('g[0-9]{1,7}',key):
        url=f'https://www.gutenberg.org/cache/epub/{key[1:]}/pg{key[1:]}.cover.medium.jpg'
    elif re.fullmatch('[0-9]{1,11}',key):
        url=f'https://covers.openlibrary.org/b/id/{key}-M.jpg?default=false'
    else:raise HTTPException(404)
    try:
        raw=await discover.fetch(url,600000)
    except HTTPException as exc:
        if exc.status_code!=502 or key.startswith('g'):raise
        raw=await discover.fetch(url.replace('-M.jpg','-L.jpg'),1500000)
    if not raw.startswith(b'\xff\xd8\xff'):raise HTTPException(404)
    if len(raw)<=100000:
        if len(_discovery_covers)>=40:_discovery_covers.pop(next(iter(_discovery_covers)))
        _discovery_covers[key]=raw
    return Response(raw,media_type='image/jpeg')

class Acquire(BaseModel):
    url:str=Field('',max_length=700)
    token:str=Field('',max_length=64)
    owner:str=Field(max_length=40)

@app.post('/api/discover/import')
async def acquire(request:Request,payload:Acquire):
    import io
    uid=discovery_user(request)
    if uid!=payload.owner:raise HTTPException(403,'Account changed.')
    limit(request,'acquire',60,3600)
    if payload.token:
        name,raw=await asyncio.to_thread(discover.read_inbox,uid,payload.token)
    else:
        url=discover.book_url(payload.url)
        name=url.rsplit('/',1)[1]
        raw=await discover.fetch(url,min(config.MAX_UPLOAD,64000000),request=request)
        if not raw.startswith(b'PK'):raise HTTPException(422,'Source did not return an EPUB. Open its book page instead.')
    if await request.is_disconnected():raise HTTPException(499,'Cancelled.')
    return await upload_book(request,UploadFile(io.BytesIO(raw),filename=name))

@app.get('/api/discover/folder')
def folder(request:Request):
    uid=discovery_user(request)
    limit(request,'inbox',30,60)
    return {'path':str(discover.inbox(uid)), 'items':[{'token':t,'name':f.name} for t,f,_ in discover.files(uid)]}

@app.get('/{path:path}')
async def spa_fallback(path:str):
    if path.startswith('api/') or '.' in path:
        raise HTTPException(404,'Not found.')
    return FileResponse(config.BASE_DIR/'static'/'index.html')


async def dispatch_preloads(event):
    """Durable FIFO queue for a single ASGI process with one inference job at a time."""
    purge_at=time.monotonic()+3600
    while True:
        if time.monotonic()>purge_at:
            await asyncio.to_thread(purge_bin)
            purge_at=time.monotonic()+3600
        event.clear()
        if config.ENV=='desktop':await asyncio.to_thread(comfort.conserve,local_speech)
        if not preload_tasks:
            with connect() as db:
                row=next((r for r in db.execute("SELECT * FROM preload_jobs WHERE status='queued' ORDER BY priority DESC,updated_at,book_id") if not battery_blocked(db,r['user_id'])),None)
            if row:
                job=dict(row)
                task=asyncio.create_task(run_preload(job['user_id'],job['book_id'],job['voice'],job['language'],job['speed'],job['chapter'],job['end_chapter']))
                preload_tasks[job['book_id']]=task
                task.add_done_callback(lambda _: event.set())
        try:
            await asyncio.wait_for(event.wait(),timeout=5)
        except asyncio.TimeoutError:
            pass


@app.exception_handler(RequestValidationError)
async def invalid_input(request,exc):
    # Do not echo passwords or non-finite floats in validation errors.
    return JSONResponse(status_code=422,content={'detail':[{'loc':list(e['loc']),'msg':e['msg'],'type':e['type']} for e in exc.errors()]})
