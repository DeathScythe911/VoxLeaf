"""Offline integration tests. Google API tests require live project credentials and billing."""
import io
import os
import sys
import tempfile
import zipfile
from pathlib import Path

TEST_DIR = tempfile.TemporaryDirectory(prefix='voxleaf-test-')
os.environ['DATA_DIR'] = TEST_DIR.name
os.environ['AUDIO_COMPRESSION'] = 'wav'
os.environ.pop('GOOGLE_APPLICATION_CREDENTIALS',None)
os.environ.pop('K_SERVICE',None)

import pymupdf as fitz
from docx import Document
from fastapi.testclient import TestClient
from voxleaf.main import app
from voxleaf.processing import extract, segments_for_chapter, Chapter


def get_client():
    return TestClient(app)


def register(c,email):
    r=c.post('/api/auth/register',json={'name':'Test Reader','email':email,'password':'a-sufficiently-secure-test-password'})
    assert r.status_code==200, r.text
    return r.json()['user']


def upload(c,name,raw):
    return c.post('/api/books',files={'file':(name,raw,'application/octet-stream')})


def epub_file():
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z:
        z.writestr('mimetype','application/epub+zip')
        z.writestr('META-INF/container.xml','''<?xml version="1.0"?><container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf"/></rootfiles></container>''')
        z.writestr('OEBPS/content.opf','''<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="2.0"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Sample EPUB</dc:title><dc:creator>Sample Author</dc:creator><dc:language>en</dc:language></metadata><manifest><item id="ch1" href="chapter1.xhtml" media-type="application/xhtml+xml"/><item id="ch2" href="chapter2.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="ch1"/><itemref idref="ch2"/></spine></package>''')
        z.writestr('OEBPS/chapter1.xhtml','<html><body><h1>First Day</h1><p>Hello from EPUB chapter one.</p></body></html>')
        z.writestr('OEBPS/chapter2.xhtml','<html><body><h1>Day Two</h1><p>Goodbye from chapter two.</p></body></html>')
    return buf.getvalue()


def docx_file():
    buf=io.BytesIO()
    doc=Document();doc.core_properties.title='Sample Word Book';doc.add_heading('Chapter One',level=1)
    doc.add_paragraph('First paragraph of the Microsoft Word document.')
    doc.add_heading('Chapter Two',level=1);doc.add_paragraph('Second paragraph of the Microsoft Word document.')
    doc.save(buf);return buf.getvalue()


def pdf_file(text='This is a long readable PDF paragraph, it has enough words to be processed. '*3):
    d=fitz.open();p=d.new_page();p.insert_textbox(fitz.Rect(60,60,520,400),text,fontsize=12)
    raw=d.tobytes();d.close();return raw


def test_api_and_public_site():
    c=get_client()
    assert c.get('/').status_code==200
    assert 'VoxLeaf' in c.get('/').text
    assert c.get('/static/styles.css').status_code==200
    assert c.get('/api/health').json()['status']=='ok'
    assert c.get('/api/me').status_code==401
    assert c.get('/api/config').json()['cloud_ready'] is False


def test_guest_sample_reader_and_bookmarks():
    c=get_client();r=c.post('/api/auth/guest')
    assert r.status_code==200,r.text
    assert r.json()['user']['guest']==1
    books=c.get('/api/books').json()['books'];assert len(books)==1
    book=books[0];assert book['title']=='The Art of Listening'
    detail=c.get('/api/books/'+book['id']).json()
    assert detail['book']['chapter_count']>=2
    chapter=c.get(f"/api/books/{book['id']}/chapters/0").json()
    assert len(chapter['segments'])>=1
    assert c.put(f"/api/books/{book['id']}/progress",json={'chapter':0,'segment':1,'seconds':2.3}).status_code==200
    assert c.post(f"/api/books/{book['id']}/bookmarks",json={'chapter':0,'segment':0,'note':'Favorite'}).status_code==201
    marks=c.get(f"/api/books/{book['id']}/bookmarks").json()['bookmarks']; assert len(marks)==1
    assert c.delete(f"/api/books/{book['id']}/bookmarks/{marks[0]['id']}").status_code==200
    assert c.get(f"/api/books/{book['id']}/search",params={'q':'story'}).status_code==200
    assert c.delete('/api/account').status_code==200
    assert c.get('/api/me').status_code==401


def test_upload_supported_formats_and_chapters():
    c=get_client();register(c,'upload-tests@example.com')
    cases=[('sample.epub',epub_file(),2),('sample.docx',docx_file(),2),
           ('sample.pdf',pdf_file(),1),('notes.txt',b'The quick brown fox.\n\nA second paragraph.',1),
           ('notes.md',b'# Topic\n\nA quick study note.',1),
           ('page.html',b'<html><head><title>Page Title</title></head><body><h1>Introduction</h1><p>Hello reader.</p></body></html>',1),
           ('notes.rtf',b'{\\rtf1\\ansi This is an RTF paragraph.\\par Here is another line.}',1)]
    for name,raw,min_chapters in cases:
        result=upload(c,name,raw)
        assert result.status_code==201,(name,result.status_code,result.text)
        book_id=result.json()['book_id']
        details=c.get(f'/api/books/{book_id}').json()
        assert len(details['chapters'])>=min_chapters
        chapter=c.get(f'/api/books/{book_id}/chapters/0').json()
        assert chapter['segments'],name
    book_list=c.get('/api/books').json()['books']
    assert len(book_list)==len(cases)
    epub=next(b for b in book_list if b['format']=='.epub')
    assert epub['title']=='Sample EPUB' and epub['author']=='Sample Author'
    assert c.patch(f"/api/books/{epub['id']}/settings",json={'narrator':'device:default','listening_language':'en-US','speed':1.25,'pitch':0}).status_code==200
    assert c.get(f"/api/books/{epub['id']}").json()['book']['speed']==1.25
    assert c.delete(f"/api/books/{epub['id']}").status_code==200
    assert c.get(f"/api/books/{epub['id']}").status_code==404


def test_auth_and_per_user_isolation():
    a=get_client();b=get_client()
    register(a,'alice@example.com');register(b,'bob@example.com')
    doc=upload(a,'private.txt',b'Highly confidential content belonging to Alice, never Bob.')
    assert doc.status_code==201,doc.text
    book_id=doc.json()['book_id']
    assert b.get('/api/books').json()['books']==[]
    assert b.get(f'/api/books/{book_id}').status_code==404
    assert b.get(f'/api/books/{book_id}/chapters/0').status_code==404
    assert b.delete(f'/api/books/{book_id}').status_code==404
    assert b.put(f'/api/books/{book_id}/progress',json={'chapter':0,'segment':0}).status_code==404
    assert a.get(f'/api/books/{book_id}').status_code==200
    assert a.post('/api/auth/logout').status_code==200
    assert a.get('/api/books').status_code==401
    wrong=a.post('/api/auth/login',json={'email':'alice@example.com','password':'wrong'})
    assert wrong.status_code==401
    assert a.post('/api/auth/login',json={'email':'alice@example.com','password':'a-sufficiently-secure-test-password'}).status_code==200


def test_bad_files_no_google_and_input_validation():
    c=get_client();register(c,'invalid@example.com')
    assert upload(c,'evil.exe',b'bad').status_code==415
    assert upload(c,'fake.pdf',b'not a pdf').status_code==422
    assert upload(c,'fake.epub',b'not a zip').status_code==422
    empty=upload(c,'empty.txt',b'')
    assert empty.status_code==422
    assert c.get('/api/voices').json()['voices']==[]
    scanned=pdf_file('')
    assert upload(c,'scanned.pdf',scanned).status_code==422
    good=upload(c,'hello.txt',b'Hello reader. This is a real text upload.')
    book_id=good.json()['book_id'];assert good.status_code==201
    audio=c.post(f'/api/books/{book_id}/audio',json={'chapter':0,'segment':0,'voice':'fake','language':'en-US'})
    assert audio.status_code==503
    assert c.post('/api/voice-preview',json={'voice':'fake','language':'en-US'}).status_code==503
    assert c.put(f'/api/books/{book_id}/progress',json={'chapter':0,'segment':999}).status_code==422
    assert c.post(f'/api/books/{book_id}/progress-beacon',json={'chapter':0,'segment':0}).status_code==200


def test_segmentation_keeps_paragraph_identity_and_sentence_limits():
    p='Every test sentence ends. '*100
    segments=segments_for_chapter(Chapter('Title',[p,'Second paragraph.']))
    assert len(segments)>=3
    assert all(len(t)<=950 for _,t in segments)
    assert segments[-1][0]==1
    assert all(idx==0 for idx,_ in segments[:-1])


def test_mocked_google_audio_translation_and_cache(monkeypatch):
    """Exercise real API integration wiring without making billable cloud requests."""
    from voxleaf.cloud import GoogleCloud, google
    calls = {'tts': 0, 'translation': 0}
    async def fake_voices():
        return [
            {'name':'en-US-Neural2-A','languages':['en-US'],'family':'Neural2','supports_pitch_and_speed':True},
            {'name':'fr-FR-Neural2-A','languages':['fr-FR'],'family':'Neural2','supports_pitch_and_speed':True},
        ]
    async def fake_synthesize(text, voice, language, speed=1, pitch=0):
        calls['tts'] += 1
        assert voice.endswith('-A')
        return b'ID3FAKE_MP3_FOR_TEST'
    async def fake_translate(text, target_language, source_language=None):
        calls['translation'] += 1
        return 'Bonjour le lecteur. Ceci est un passage traduit.'

    monkeypatch.setattr(GoogleCloud,'ready',property(lambda self: True))
    monkeypatch.setattr(google,'voices',fake_voices)
    monkeypatch.setattr(google,'synthesize',fake_synthesize)
    monkeypatch.setattr(google,'translate',fake_translate)
    c=get_client();register(c,'cloud-test@example.com')
    result=upload(c,'chapter.txt',b'Hello reader. This is a book used to test real integration paths.')
    assert result.status_code==201,result.text
    ident=result.json()['book_id']
    payload={'chapter':0,'segment':0,'voice':'en-US-Neural2-A','language':'en-US','speed':1,'pitch':0}
    a=c.post(f'/api/books/{ident}/audio',json=payload)
    assert a.status_code==200,a.text
    assert a.content==b'ID3FAKE_MP3_FOR_TEST'
    b=c.post(f'/api/books/{ident}/audio',json=payload)
    assert b.status_code==200 and b.content==a.content
    assert calls['tts']==1, 'cached segments should not be synthesized twice'
    payload.update(voice='fr-FR-Neural2-A',language='fr-FR')
    foreign=c.post(f'/api/books/{ident}/audio',json=payload)
    assert foreign.status_code==200,foreign.text
    assert calls['tts']==2 and calls['translation']==1
    foreign_again=c.post(f'/api/books/{ident}/audio',json=payload)
    assert foreign_again.status_code==200
    assert calls['tts']==2 and calls['translation']==1
    assert c.get('/api/me').json()['usage']['tts']>0
    assert c.get('/api/me').json()['usage']['translation']>0


def test_local_ai_without_models_is_optional():
    from voxleaf.local_speech import local_speech
    c=get_client(); register(c,'no-local@example.com')
    cfg=c.get('/api/config').json()
    assert 'local_tts_ready' in cfg and 'local_stt_ready' in cfg
    assert c.get('/api/local/status').status_code==200
    if not local_speech.tts_ready:
        assert c.post('/api/voice-preview',json={'voice':'local:af_heart','language':'en-US'}).status_code in (422,503)
    if not local_speech.stt_ready:
        command=c.post('/api/speech/recognize',files={'file':('command.webm',b'fake-audio','audio/webm')})
        assert command.status_code==503
        assert 'Whisper' in command.json()['detail']


def test_local_ai_audio_preview_recognition_caching_isolation(monkeypatch):
    """Mock model inference, but test the real secure routes and local/cloud split.

    Actual ONNX and Whisper models are downloaded separately on the Windows PC.
    """
    from voxleaf.local_speech import LocalSpeech, local_speech
    from voxleaf.cloud import GoogleCloud
    generated = {'tts': 0, 'stt': 0}
    monkeypatch.setattr(GoogleCloud,'ready',property(lambda self: False))
    monkeypatch.setattr(LocalSpeech,'tts_ready',property(lambda self: True))
    monkeypatch.setattr(LocalSpeech,'stt_ready',property(lambda self: True))

    async def local_voices():
        return [{'name':'local:af_heart','label':'Heart','languages':['en-US'],
                 'family':'Kokoro · free/offline','engine':'local','supports_pitch_and_speed':False}]
    async def local_synthesize(text,voice,lang,speed=1):
        assert voice=='local:af_heart' and lang=='en-US' and text.strip()
        generated['tts']+=1
        return b'RIFFfake-wave-audio-for-test'
    async def local_recognize(data):
        assert data==b'WEBM_AUDIO_BYTES'
        generated['stt']+=1
        return 'Pause'
    monkeypatch.setattr(local_speech,'voices',local_voices)
    monkeypatch.setattr(local_speech,'synthesize',local_synthesize)
    monkeypatch.setattr(local_speech,'recognize',local_recognize)

    a=get_client(); b=get_client()
    register(a,'local-alice@example.com'); register(b,'local-bob@example.com')
    uploaded=upload(a,'localbook.txt',b'Local AI speaks English audiobook passages for free.')
    assert uploaded.status_code==201
    book_id=uploaded.json()['book_id']
    voice_list=a.get('/api/voices').json()['voices']
    assert len(voice_list)==1 and voice_list[0]['name']=='local:af_heart'
    preview=a.post('/api/voice-preview',json={'voice':'local:af_heart','language':'en-US'})
    assert preview.status_code==200 and preview.headers['content-type'].startswith('audio/wav')
    assert generated['tts']==1

    body={'chapter':0,'segment':0,'voice':'local:af_heart','language':'en-US','speed':1.0,'pitch':0}
    first=a.post(f'/api/books/{book_id}/audio',json=body)
    assert first.status_code==200 and first.headers['content-type'].startswith('audio/wav')
    second=a.post(f'/api/books/{book_id}/audio',json=body)
    assert second.status_code==200 and first.content==second.content
    assert generated['tts']==2, 'Second playback must be served from cached WAV, not rerun model'
    assert b.post(f'/api/books/{book_id}/audio',json=body).status_code==404
    assert a.post(f'/api/books/{book_id}/audio',json={**body,'voice':'local:fake'}).status_code==422
    assert a.post(f'/api/books/{book_id}/audio',json={**body,'language':'fr-FR'}).status_code==422
    assert a.post(f'/api/books/{book_id}/audio',json={**body,'speed':2.5}).status_code==422
    mic=a.post('/api/speech/recognize?engine=local',files={'file':('command.webm',b'WEBM_AUDIO_BYTES','audio/webm')})
    assert mic.status_code==200 and mic.json()=={'transcript':'Pause','engine':'local'}
    assert generated['stt']==1
    assert a.post('/api/speech/recognize?engine=google',files={'file':('command.webm',b'WEBM_AUDIO_BYTES','audio/webm')}).status_code==503
    assert a.get('/api/me').json()['usage'].get('tts',0)==0, 'Local requests must not count as Google charges'


def test_local_engine_generates_valid_wave_and_passes_audio_to_transcriber(monkeypatch):
    """Verify the documented Kokoro and Faster-Whisper Python calling conventions."""
    import numpy as np
    import wave
    from voxleaf.local_speech import local_speech

    class DummyKokoro:
        def get_voices(self): return ['af_heart']
        def create(self, text, voice, speed, lang):
            assert text=='A brief sentence.' and voice=='af_heart'
            assert speed==1.1 and lang=='en-us'
            return np.array([0, -0.5, 0.5, 0], dtype=np.float32), 24000
    monkeypatch.setattr(local_speech,'_kokoro',lambda:DummyKokoro())
    wav=local_speech._tts_sync('A brief sentence.','local:af_heart','en-US',1.1)
    with wave.open(io.BytesIO(wav),'rb') as reader:
        assert reader.getnchannels()==1 and reader.getsampwidth()==2
        assert reader.getframerate()==24000 and reader.getnframes()==4

    class DummySegment:
        text='Next chapter.'
    class DummyWhisper:
        def transcribe(self,file,**kwargs):
            assert file.read()==b'WEBM'; assert kwargs['beam_size']==5
            return iter([DummySegment()]),object()
    monkeypatch.setattr(local_speech,'_whisper',lambda:DummyWhisper())
    assert local_speech._stt_sync(b'WEBM')=='Next chapter.'


def test_whole_book_preload_reuses_cached_audio_and_is_private(monkeypatch):
    """Real background job, fake local inference; no model downloads or cloud fees."""
    import time
    import asyncio
    from voxleaf.main import rate_buckets
    rate_buckets.clear()  # Reset shared IP limiter between independent API tests.
    from voxleaf.local_speech import LocalSpeech, local_speech

    monkeypatch.setattr(LocalSpeech, 'tts_ready', property(lambda self: True))
    async def voices():
        return [{'name':'local:af_heart','languages':['en-US'],'engine':'local',
                 'family':'Kokoro','supports_pitch_and_speed':False}]
    generated=[]
    async def synth(text,voice,language,speed):
        assert voice=='local:af_heart' and language=='en-US'
        generated.append(text)
        await asyncio.sleep(0.01)
        return b'RIFF-mocked-audio'
    monkeypatch.setattr(local_speech,'voices',voices)
    monkeypatch.setattr(local_speech,'synthesize',synth)

    with get_client() as owner, get_client() as stranger:
        register(owner,'preload-owner@example.com')
        register(stranger,'preload-other@example.com')
        text=' '.join(f'An interesting passage number {n} continues the story.' for n in range(75))
        r=upload(owner,'chapter.txt',text.encode())
        assert r.status_code==201, r.text
        book_id=r.json()['book_id']
        details=owner.get(f'/api/books/{book_id}/chapters/0').json()
        total=len(details['segments'])
        assert total>1
        assert owner.get(f'/api/books/{book_id}/preload').json()['job'] is None
        assert stranger.get(f'/api/books/{book_id}/preload').status_code==404
        assert stranger.post(f'/api/books/{book_id}/preload',json={'voice':'local:af_heart','language':'en-US'}).status_code==404
        assert owner.post(f'/api/books/{book_id}/preload',json={'voice':'en-US-Neural2-A','language':'en-US'}).status_code==422
        payload={'voice':'local:af_heart','language':'en-US','speed':1.0}
        assert owner.post(f'/api/books/{book_id}/preload',json=payload).status_code==202
        assert owner.post(f'/api/books/{book_id}/preload',json=payload).status_code==409
        for _ in range(100):
            job=owner.get(f'/api/books/{book_id}/preload').json()['job']
            if job['status'] in ('complete','failed'): break
            time.sleep(0.03)
        assert job['status']=='complete',job
        assert job['completed']==total
        assert len(generated)==total
        assert owner.get('/api/me').json()['usage'].get('tts',0)==0
        # Play a cached passage while the voice is still selected. No regeneration.
        audio=owner.post(f'/api/books/{book_id}/audio',json={**payload,'chapter':0,'segment':0})
        assert audio.status_code==200 and audio.content==b'RIFF-mocked-audio'
        assert len(generated)==total
        # Repeating the entire preload reuses disk audio rather than re-synthesizing.
        assert owner.post(f'/api/books/{book_id}/preload',json=payload).status_code==202
        for _ in range(100):
            job=owner.get(f'/api/books/{book_id}/preload').json()['job']
            if job['status']=='complete': break
            time.sleep(0.02)
        assert job['status']=='complete' and len(generated)==total


def test_exact_bookmark_audio_timestamp_and_resume_progress():
    from voxleaf.main import rate_buckets
    rate_buckets.clear()
    c=get_client();register(c,'exact-resume@example.com')
    book=upload(c,'positions.txt',b'First sentence. Second sentence. Third sentence.')
    assert book.status_code==201
    book_id=book.json()['book_id']
    assert c.put(f'/api/books/{book_id}/progress',json={'chapter':0,'segment':0,'seconds':14.375}).status_code==200
    detail=c.get(f'/api/books/{book_id}').json()['book']
    assert detail['progress_seconds']==14.375
    assert c.post(f'/api/books/{book_id}/bookmarks',json={'chapter':0,'segment':0,'seconds':12.75,'note':'Start here'}).status_code==201
    marks=c.get(f'/api/books/{book_id}/bookmarks').json()['bookmarks']
    assert marks[0]['seconds']==12.75 and marks[0]['note']=='Start here'
    assert c.post(f'/api/books/{book_id}/bookmarks',json={'chapter':0,'segment':999,'seconds':1}).status_code==422
    assert c.post(f'/api/books/{book_id}/bookmarks',json={'chapter':0,'segment':0,'seconds':-1}).status_code==422
    # Saved position is in the same database used by the original VoxLeaf install.
    assert c.get('/api/books').json()['books'][0]['progress_seconds']==14.375


def test_prepare_one_chapter_then_book(monkeypatch):
    import time
    from voxleaf.local_speech import LocalSpeech, local_speech
    from voxleaf.main import rate_buckets
    rate_buckets.clear()
    generated = []
    async def voices():
        return [dict(name='local:af_heart', languages=['en-US'],engine='local',supports_pitch_and_speed=False)]
    async def synth(text,*args):
        generated.append(text)
        return b'RIFF-mock'
    monkeypatch.setattr(LocalSpeech,'tts_ready',property(lambda self:True))
    monkeypatch.setattr(local_speech,'voices',voices)
    monkeypatch.setattr(local_speech,'synthesize',synth)
    with get_client() as c:
        register(c,'chapterprep@example.com')
        book=upload(c,'two.epub',epub_file()).json()['book_id']
        url=f'/api/books/{book}/preload'
        body=dict(voice='local:af_heart',language='en-US',speed=1.0)
        for invalid in (-1,True,1.3,'1',999):
            assert c.post(url,json=dict(body,chapter=invalid)).status_code in (422,404)
        def prepare(**kwargs):
            r=c.post(url,json=dict(body,**kwargs))
            assert r.status_code==202,r.text
            for _ in range(120):
                job=c.get(url).json()['job']
                if job['status']=='complete':return job
                time.sleep(.03)
            raise AssertionError(job)
        job=prepare(chapter=0)
        assert job['chapter']==0 and job['total']==job['completed']==1
        assert len(generated)==1 and 'chapter one' in generated[0]
        job=prepare()
        assert job['chapter'] is None and job['total']==job['completed']==2
        assert len(generated)==2 and 'chapter two' in generated[1]


def test_desktop_upgrade_uses_versioned_uncached_assets(monkeypatch):
    from voxleaf import config
    monkeypatch.setattr(config,'ENV','desktop')
    with get_client() as client:
        index=client.get('/?studio=1.4.2')
        assert index.headers['cache-control']=='no-store'
        assert 'VoxLeaf Studio 1.4.2' in index.text
        for asset in ('styles.css','studio.css','app.js','studio.js'):
            path='/static/'+asset+'?v=studio-1.4.2'
            assert path in index.text
            response=client.get(path)
            assert response.status_code==200 and response.headers['cache-control']=='no-store'
        assert 'studio-library-tools' in response.text
