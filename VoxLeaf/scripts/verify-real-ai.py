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

ROOT=Path(__file__).resolve().parent.parent
MODELS=Path(os.environ.get('LOCAL_SPEECH_MODEL_DIR',ROOT/'data/models')).resolve()
BASE='http://127.0.0.1:18765'

def epub():
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:
        z.writestr('META-INF/container.xml','<container><rootfiles><rootfile full-path="book.opf"/></rootfiles></container>')
        z.writestr('book.opf','<package xmlns:dc="http://purl.org/dc/elements/1.1/"><metadata><dc:title>Real Narration Test</dc:title><dc:language>en</dc:language></metadata><manifest><item id="a" href="a.html"/><item id="b" href="b.html"/></manifest><spine><itemref idref="a"/><itemref idref="b"/></spine></package>')
        z.writestr('a.html','<h1>Chapter One</h1><p>Welcome to VoxLeaf. This is the first chapter of our audiobook.</p>')
        z.writestr('b.html','<h1>Chapter Two</h1><p>The story continues. Save your place and return to listen tomorrow.</p>')
    return b.getvalue()

def wait_job(c,book):
    for _ in range(300):
        job=c.get(f'/api/books/{book}/preload').json()['job']
        if job and job['status'] in ('failed','complete'):return job
        time.sleep(.2)
    raise AssertionError('Job timed out')

def main():
    report={};start=time.monotonic()
    with tempfile.TemporaryDirectory(prefix='voxleaf-live-') as data:
        env={**os.environ,'DATA_DIR':data,'LOCAL_SPEECH_MODEL_DIR':str(MODELS),'APP_ENV':'development','COOKIE_SECURE':'false','ENABLE_GOOGLE_CLOUD':'false','AUDIO_COMPRESSION':'mp3','OMP_NUM_THREADS':'2'}
        log=open(Path(data)/'server.log','w')
        process=None
        def boot():
            proc=subprocess.Popen([sys.executable,'-m','uvicorn','voxleaf.main:app','--port','18765'],cwd=ROOT,env=env,stdout=log,stderr=log)
            for _ in range(150):
                try:
                    if httpx.get(BASE+'/api/health',trust_env=False).status_code==200:return proc
                except httpx.HTTPError:pass
                if proc.poll() is not None:raise AssertionError('Server failed; inspect server.log')
                time.sleep(.1)
            proc.terminate();raise AssertionError('Startup timed out')
        def stop(proc):
            proc.terminate();proc.wait(timeout=90)
        try:
            process=boot()
            with httpx.Client(base_url=BASE,trust_env=False,timeout=120) as c,httpx.Client(base_url=BASE,trust_env=False,timeout=120) as other:
                for client,email in [(c,'owner@example.com'),(other,'other@example.com')]:
                    assert client.post('/api/auth/register',json={'email':email,'password':'disposable-test-password','name':'Test Reader'}).status_code==200
                assert c.get('/api/config').json()['local_stt_ready']
                assert not c.get('/api/config').json()['cloud_ready']
                voices=c.get('/api/voices').json()['voices'];report['voices']=len(voices)
                doc=Document();doc.add_heading('Chapter One',1);doc.add_paragraph('The document is ready for narration.');b=io.BytesIO();doc.save(b)
                pdf=fitz.open();page=pdf.new_page();page.insert_text((60,60),'The PDF document is ready for narration.');rawpdf=pdf.tobytes();pdf.close()
                ids=[];audio_body={'chapter':0,'segment':0,'voice':'local:af_heart','language':'en-US'}
                for name,raw in [('test.epub',epub()),('test.docx',b.getvalue()),('test.pdf',rawpdf)]:
                    r=c.post('/api/books',files={'file':(name,raw)});assert r.status_code==201,r.text
                    book=r.json()['book_id'];ids.append(book)
                    audio=c.post(f'/api/books/{book}/audio',json=audio_body);assert audio.status_code==200,audio.text
                    assert audio.headers['content-type'].startswith('audio/mpeg')
                    decoded=subprocess.run(['ffmpeg','-v','error','-i','pipe:0','-f','null','-'],input=audio.content,capture_output=True)
                    assert decoded.returncode==0
                    assert other.post(f'/api/books/{book}/audio',json=audio_body).status_code==404
                report['real_upload_synthesis_decode']=['EPUB','DOCX','PDF']
                book=ids[0];preload={'voice':'local:af_heart','language':'en-US','speed':1}
                url=f'/api/books/{book}/preload'
                assert other.post(url,json={**preload,'chapter':1}).status_code==404
                assert c.post(url,json={**preload,'chapter':99}).status_code==404
                for index in (1,0):
                    r=c.post(url,json={**preload,'chapter':index})
                    assert r.status_code==202,r.text
                    job=wait_job(c,book)
                    assert job['chapter']==index and job['total']==job['completed']==1 and job['status']=='complete',job
                    files={p:p.stat().st_mtime_ns for p in Path(data,'audio').rglob('*.mp3')}
                    playback=c.post(f'/api/books/{book}/audio',json={**audio_body,'chapter':index,'speed':1.0})
                    assert playback.status_code==200 and playback.content
                    assert files=={p:p.stat().st_mtime_ns for p in Path(data,'audio').rglob('*.mp3')}
                report['chapter_cache_and_privacy']='passed'
                assert c.post(url,json=preload).status_code==202
                job=wait_job(c,book)
                assert job['status']=='complete' and job['chapter'] is None and job['total']==2 and job['bytes_generated']==0,job
                report['two_chapter_whole_book']='passed'
                preview=c.post('/api/voice-preview',json={'voice':'local:af_heart','language':'en-US'})
                r=c.post('/api/speech/recognize',files={'file':('speech.wav',preview.content,'audio/wav')})
                assert r.status_code==200,r.text
                assert 'story' in r.json()['transcript'].lower(),r.text
                report['whisper_transcript']=r.json()['transcript']
                assert c.put(f'/api/books/{book}/progress',json={'chapter':1,'segment':0,'seconds':2.75,'revision':0}).status_code==200
                assert c.post(f'/api/books/{book}/bookmarks',json={'chapter':1,'segment':0,'seconds':2.5,'note':'Continue here'}).status_code==201
                c.patch(f'/api/books/{book}/settings',json={'narrator':'local:af_heart','listening_language':'en-US','speed':1.25,'pitch':0})
                # A 25,000-character test book is substantial enough for restart/cancel tests;
                # it is NOT a full-length novel benchmark.
                longtext='\n\n'.join(f'Chapter {n}\n\nThe story continues with another day of reading and listening.' for n in range(1,301))
                longbook=c.post('/api/books',files={'file':('long.txt',longtext.encode())}).json()['book_id']
                assert c.post(f'/api/books/{longbook}/preload',json=preload).status_code==202
                time.sleep(.7);stop(process);process=None;process=boot()
                job=c.get(f'/api/books/{longbook}/preload').json()['job'];assert job['status'] in ('queued','running','complete'),job
                assert c.post(f'/api/books/{longbook}/preload/cancel').status_code==200
                detail=c.get(f'/api/books/{book}').json()['book'];assert detail['progress_seconds']==2.75 and detail['narrator']=='local:af_heart'
                assert c.get(f'/api/books/{book}/bookmarks').json()['bookmarks'][0]['seconds']==2.5
                assert other.get(f'/api/books/{book}').status_code==404
                c.post('/api/auth/logout')
                assert c.post('/api/auth/login',json={'email':'owner@example.com','password':'disposable-test-password'}).status_code==200
                assert c.get(f'/api/books/{book}').json()['book']['progress_seconds']==2.75
                report['restart_cancel_resume_login_privacy']='passed'
        finally:
            if process and process.poll() is None:stop(process)
            log.close()
        report['elapsed_seconds']=round(time.monotonic()-start,2)
        print(json.dumps(report,indent=2))
if __name__=='__main__':main()
