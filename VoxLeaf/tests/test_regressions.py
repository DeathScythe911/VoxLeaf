import asyncio
import io
import wave
import time
import pytest
from test_app import get_client, register, upload
from voxleaf.main import rate_buckets

@pytest.fixture(autouse=True)
def reset_limits():
    rate_buckets.clear()


def test_stale_device_cannot_replace_newer_progress():
    a=get_client();register(a,'revisions@example.com')
    book=upload(a,'test.txt',b'This is the first readable sentence.').json()['book_id']
    url=f'/api/books/{book}/progress'
    b=get_client();b.cookies.update(a.cookies)
    old=b.get(f'/api/books/{book}').json()['book']['progress_revision']
    r=a.put(url,json={'chapter':0,'segment':0,'seconds':12.75,'revision':old})
    assert r.json()['revision']==old+1
    assert b.put(url,json={'chapter':0,'segment':0,'seconds':1,'revision':old}).status_code==409
    assert a.get(f'/api/books/{book}').json()['book']['progress_seconds']==12.75
    assert a.put(url,json={'chapter':0,'segment':0,'seconds':-1}).status_code==422


def test_cloud_credentials_do_not_enable_billing(monkeypatch,tmp_path):
    from voxleaf.cloud import GoogleCloud
    credential=tmp_path/'key.json';credential.write_text('{}')
    monkeypatch.setenv('GOOGLE_APPLICATION_CREDENTIALS',str(credential))
    monkeypatch.delenv('ENABLE_GOOGLE_CLOUD',raising=False)
    assert GoogleCloud().ready is False
    monkeypatch.setenv('ENABLE_GOOGLE_CLOUD','true')
    assert GoogleCloud().ready is True


def test_cross_site_and_unicode_cookie():
    c=get_client()
    assert c.post('/api/auth/guest',headers={'sec-fetch-site':'cross-site'}).status_code==403
    c.cookies.set('voxleaf_session','malformed')
    assert c.get('/api/me').status_code==401


def configure_speech(monkeypatch):
    from voxleaf.local_speech import LocalSpeech,local_speech
    monkeypatch.setattr(LocalSpeech,'tts_ready',property(lambda self:True))
    async def voices():
        return [{'name':'local:af_heart','languages':['en-US'],'engine':'local','supports_pitch_and_speed':False}]
    async def synth(*args):
        result=io.BytesIO()
        with wave.open(result,'wb') as f:
            f.setnchannels(1);f.setsampwidth(2);f.setframerate(24000);f.writeframes(b'\0\0'*24000)
        return result.getvalue()
    monkeypatch.setattr(local_speech,'voices',voices)
    monkeypatch.setattr(local_speech,'synthesize',synth)


def test_real_mp3_encoding_cache_and_quota(monkeypatch):
    import shutil
    if not shutil.which('ffmpeg'):pytest.skip('ffmpeg required')
    configure_speech(monkeypatch);monkeypatch.setenv('AUDIO_COMPRESSION','mp3')
    c=get_client();register(c,'compression@example.com')
    book=upload(c,'test.txt',b'The audiobook is ready for listening.').json()['book_id']
    url=f'/api/books/{book}/audio';body={'chapter':0,'segment':0,'voice':'local:af_heart','language':'en-US'}
    a=c.post(url,json=body)
    assert a.status_code==200,a.text
    assert a.headers['content-type'].startswith('audio/mpeg')
    assert len(a.content)<48000
    assert c.post(url,json=body).content==a.content
    monkeypatch.setenv('MAX_USER_AUDIO_MB','0')
    assert c.post(url,json={**body,'speed':1.5}).status_code==507


def test_queue_survives_restart_and_cancellation(monkeypatch):
    from voxleaf.db import connect,init_db
    configure_speech(monkeypatch)
    c=get_client();register(c,'restart@example.com')
    book=upload(c,'test.txt',b'The audiobook is ready.').json()['book_id']
    body={'voice':'local:af_heart','language':'en-US'}
    assert c.post(f'/api/books/{book}/preload',json=body).status_code==202
    with connect() as db:db.execute("UPDATE preload_jobs SET status='running' WHERE book_id=?",(book,))
    init_db()
    assert c.get(f'/api/books/{book}/preload').json()['job']['status']=='queued'
    with get_client() as running:
        running.cookies.update(c.cookies)
        for _ in range(100):
            job=running.get(f'/api/books/{book}/preload').json()['job']
            if job['status']=='complete':break
            time.sleep(.03)
        assert job['status']=='complete',job
    assert c.post(f'/api/books/{book}/preload',json=body).status_code==202
    assert c.post(f'/api/books/{book}/preload/cancel').status_code==200
    with get_client() as running:
        running.cookies.update(c.cookies);time.sleep(.1)
        assert running.get(f'/api/books/{book}/preload').json()['job']['status']=='cancelled'


def test_nonfinite_progress_returns_validation_error_without_echo():
    c=get_client();register(c,'finite@example.com')
    book=upload(c,'test.txt',b'The next chapter of the book begins here.').json()['book_id']
    for value in ('NaN','Infinity'):
        response=c.put(f'/api/books/{book}/progress',content='{"chapter":0,"segment":0,"seconds":'+value+'}',headers={'content-type':'application/json'})
        assert response.status_code==422
        assert 'input' not in response.text


def test_docx_tables_keep_reading_order():
    from docx import Document
    from voxleaf.processing import extract
    doc=Document();doc.add_paragraph('Before the table.')
    table=doc.add_table(rows=1,cols=2);table.cell(0,0).text='Left cell';table.cell(0,1).text='Right cell'
    doc.add_paragraph('After the table.')
    data=io.BytesIO();doc.save(data)
    obj=extract(data.getvalue(),'.docx','test.docx')
    assert obj.chapters[0].paragraphs==['Before the table.','Left cell | Right cell','After the table.']


def test_parser_rejects_hostile_xml_and_corrupt_archives():
    import zipfile
    c=get_client();register(c,'hostile@example.com')
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:
        z.writestr('META-INF/container.xml','<!DOCTYPE x [<!ENTITY x "nested">]><container>&x;</container>')
    assert upload(c,'bad.epub',b.getvalue()).status_code==422
    assert upload(c,'bad.docx',b'not a zip').status_code==422


def test_cancelled_job_is_not_relabelled_complete():
    from voxleaf.db import connect
    from voxleaf.main import write_preload
    c=get_client();user=register(c,'cancelled@example.com')
    book=upload(c,'test.txt',b'This is the book.').json()['book_id']
    with connect() as db:
        db.execute("INSERT INTO preload_jobs(book_id,user_id,voice,language,speed,status) VALUES(?,?,?, ?,1,'cancelled')",(book,user['id'],'local:af_heart','en-US'))
    write_preload(book,status='complete')
    assert c.get(f'/api/books/{book}/preload').json()['job']['status']=='cancelled'


def test_backup_restores_database_and_private_files(tmp_path):
    import sqlite3,subprocess,sys,tarfile
    from pathlib import Path
    source=tmp_path/'data';source.mkdir()
    for folder in ('uploads','audio'):(source/folder).mkdir()
    (source/'uploads'/'book.txt').write_text('Private book')
    (source/'audio'/'clip.mp3').write_bytes(b'private audio')
    with sqlite3.connect(source/'voxleaf.db') as db:
        db.execute('CREATE TABLE proof (value TEXT)');db.execute("INSERT INTO proof VALUES ('saved progress')")
    output=tmp_path/'backup.tar.gz'
    helper=Path(__file__).resolve().parents[1]/'scripts/backup.py'
    subprocess.run([sys.executable,str(helper),str(source),str(output)],check=True,capture_output=True)
    restored=tmp_path/'restored';restored.mkdir()
    with tarfile.open(output) as archive:archive.extractall(restored,filter='data')
    with sqlite3.connect(restored/'voxleaf.db') as db:
        assert db.execute('SELECT value FROM proof').fetchone()[0]=='saved progress'
    assert (restored/'uploads/book.txt').read_text()=='Private book'
    assert (restored/'audio/clip.mp3').read_bytes()==b'private audio'


def test_bookmark_snapshots_voice_and_playback_preferences():
    c=get_client();register(c,'mark-settings@example.com')
    book=upload(c,'test.txt',b'This is the beginning of the next chapter.').json()['book_id']
    c.patch(f'/api/books/{book}/settings',json={'narrator':'local:af_heart','listening_language':'en-US','speed':1.25,'pitch':0})
    assert c.post(f'/api/books/{book}/bookmarks',json={'chapter':0,'segment':0,'seconds':2.5,'note':'Named position'}).status_code==201
    c.patch(f'/api/books/{book}/settings',json={'narrator':'device:other','speed':1,'pitch':1})
    mark=c.get(f'/api/books/{book}/bookmarks').json()['bookmarks'][0]
    assert mark['narrator']=='local:af_heart' and mark['speed']==1.25 and mark['seconds']==2.5


def test_parser_stdout_is_only_json():
    import json,subprocess,sys
    response=subprocess.run([sys.executable,'-m','voxleaf.parse_document','.txt','test.txt'],input=b'This is the book.',capture_output=True,check=True)
    assert json.loads(response.stdout)['chapters'][0]['paragraphs']==['This is the book.']


def test_cached_listening_skips_busy_generator_and_repairs_short_file(monkeypatch):
    from pathlib import Path
    from voxleaf.db import connect
    from voxleaf.main import audio_locks
    configure_speech(monkeypatch)
    c=get_client()
    register(c,'listen-speed@example.com')
    book=upload(c,'story.txt',b'This is a passage for listening.').json()['book_id']
    url=f'/api/books/{book}/audio'
    data=dict(chapter=0,segment=0,voice='local:af_heart',language='en-US')
    wave_data=c.post(url,json=data).content
    with connect() as db:
        row=db.execute('SELECT file_path,user_id FROM audio_cache WHERE book_id=?',(book,)).fetchone()
    class Busy:
        async def __aenter__(self):
            raise AssertionError('Cached playback must never wait on generation.')
        async def __aexit__(self,*args):
            pass
    with monkeypatch.context() as m:
        m.setitem(audio_locks,row['user_id'],Busy())
        assert c.post(url,json={**data,'speed':1.0}).content==wave_data
    path=Path(row['file_path'])
    path.write_bytes(wave_data[:20])
    assert c.post(url,json=data).content==wave_data
    assert path.read_bytes()==wave_data


def test_cached_chapter_skips_inference_pipeline(monkeypatch):
    from voxleaf import main
    configure_speech(monkeypatch)
    with get_client() as c:
        register(c,'repeat-speed@example.com')
        book=upload(c,'story.txt',b'This is one passage.').json()['book_id']
        url=f'/api/books/{book}'
        body=dict(chapter=0,voice='local:af_heart',language='en-US')
        assert c.post(url+'/audio',json=dict(body,segment=0)).status_code==200
        async def unexpected(*args):
            raise AssertionError('Already prepared passage scheduled again.')
        monkeypatch.setattr(main,'cached_audio_for',unexpected)
        assert c.post(url+'/preload',json=body).status_code==202
        for _ in range(100):
            job=c.get(url+'/preload').json()['job']
            if job['status']=='complete':break
            time.sleep(.03)
        assert job['status']=='complete' and job['completed']==1 and job['bytes_generated']==0


def test_cpu_settings_are_bounded(monkeypatch):
    from types import SimpleNamespace
    from voxleaf.local_speech import cpu_options
    import os
    monkeypatch.setattr(os,'sched_getaffinity',lambda _:set(range(12)),raising=False)
    monkeypatch.setattr(os,'cpu_count',lambda:12)
    monkeypatch.setattr(os,'process_cpu_count',lambda:12,raising=False)
    opts=SimpleNamespace(add_session_config_entry=lambda *_:None)
    monkeypatch.delenv('VOXLEAF_LOW_RAM',raising=False)
    assert cpu_options(opts).intra_op_num_threads==6 and opts.enable_cpu_mem_arena
    monkeypatch.setenv('VOXLEAF_LOW_RAM','1')
    assert cpu_options(opts).intra_op_num_threads==4 and not opts.enable_cpu_mem_arena
    monkeypatch.setattr(os,'sched_getaffinity',lambda _:{0})
    assert cpu_options(opts).intra_op_num_threads==1
