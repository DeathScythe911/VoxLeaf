from test_app import get_client, register, upload
from voxleaf.db import connect
from voxleaf.main import purge_bin
from voxleaf.comfort import insights
from voxleaf.studio import lines

def test_trash_restore_and_purge():
    c=get_client()
    register(c,'recover13@sample.org')
    bid=upload(c,'story.txt',b'This is a sample story to test book recovery and user data.').json()['book_id']
    base='/api/books/'+bid
    assert c.post(base+'/bin').is_success
    assert c.get(base).status_code==404
    assert not c.get('/api/books').json()['books']
    assert c.get('/api/desk').json()['trash'][0]['id']==bid
    other=get_client()
    register(other,'recover14@sample.org')
    assert other.post(base+'/bin?restore=true').status_code==404
    assert not other.get('/api/desk').json()['trash']
    assert c.post(base+'/bin?restore=true').is_success
    assert c.get(base).is_success
    assert c.post(base+'/bin').is_success
    with connect() as db:db.execute("UPDATE books SET trashed=datetime('now','-31 days') WHERE id=?",(bid,))
    purge_bin()
    assert not c.get('/api/desk').json()['trash']

def test_queue_controls_and_recap_boundary():
    c=get_client()
    u=register(c,'queue13@sample.org')
    ids=[]
    for i in range(2):
        bid=upload(c,'one.txt',f'Chapter 1\n\nMara walks through the garden and finds an old watch. Mara smiles.\n\nChapter 2\n\nSecretEnding {i} is not in the previous chapter.'.encode()).json()['book_id']
        ids.append(bid)
        with connect() as db:db.execute("INSERT INTO preload_jobs(book_id,user_id,voice,language,speed,status,priority) VALUES(?,?,?, ?,1,'paused',?)",(bid,u['id'],'local:af_heart','en-US',i))
    assert c.post('/api/desk',json={'action':'first','book':ids[0]}).is_success
    assert c.get('/api/desk').json()['jobs'][0]['book_id']==ids[0]
    assert c.post('/api/desk',json={'action':'resume-all'}).is_success
    assert c.post('/api/desk',json={'action':'pause-all'}).is_success
    assert all(x['status']=='paused' for x in c.get('/api/desk').json()['jobs'])
    base='/api/books/'+bid
    r=c.get(base+'/recap?chapter=1&segment=0')
    assert 'SecretEnding' not in r.text and 'Mara' in r.text
    assert c.post(base+'/timeline',json=dict(voice='local:af_heart',chapter=0,segment=0,language='en-US')).json()['ready']==[]

def test_timeline_measured_audio_and_voice_isolation(monkeypatch):
    import io, wave
    from voxleaf.main import local_speech
    buf=io.BytesIO()
    with wave.open(buf,'wb') as w:
        w.setparams((1,2,24000,0,'NONE',''))
        w.writeframes(bytes(60000))
    async def synth(*args):
        return buf.getvalue()
    async def voices():
        return [dict(name='local:af_heart',languages=['en-US'],engine='local',family='Kokoro',supports_pitch_and_speed=False)]
    monkeypatch.setattr(local_speech,'voices',voices)
    monkeypatch.setattr(type(local_speech),'tts_ready',property(lambda self:True))
    monkeypatch.setattr(local_speech,'synthesize',synth)
    c=get_client()
    register(c,'timing13@sample.org')
    bid=upload(c,'voice.txt',b'This is a short sentence with enough words for narration.').json()['book_id']
    base='/api/books/'+bid
    body=dict(voice='local:af_heart',chapter=0,segment=0,language='en-US')
    r=c.post(base+'/audio',json=body)
    assert r.content==buf.getvalue(),r.content[:200]
    assert c.post(base+'/timeline',json=body).json()==dict(ready=[0],times={'0':1.25},partial=[])
    assert c.post(base+'/timeline',json=dict(body,voice='local:af_bella')).json()['times']=={}
