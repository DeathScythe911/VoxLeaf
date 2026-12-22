"""From the app root run with LOCAL_SPEECH_MODEL_DIR set, keeping the app closed."""
import os, sys, tempfile, time
from pathlib import Path
sys.path.insert(0,os.getcwd())
os.environ.setdefault('LOCAL_SPEECH_MODEL_DIR',str(Path('data/models').resolve()))
os.environ.update(APP_ENV='desktop',ENABLE_GUEST='true',AUDIO_COMPRESSION='wav',ENABLE_GOOGLE_CLOUD='false')
lines=['The rain stopped at noon. We opened the windows and listened to the quiet street.', 'Are you coming with us?', 'I put my coat on the back of the chair and looked out at the hills. Far away, the last of the clouds had faded into a line of pale blue.', 'When the train came into view, she waved.']
def run(folder):
    os.environ['DATA_DIR']=folder
    from fastapi.testclient import TestClient
    from voxleaf.main import app,local_speech
    with TestClient(app) as c:
        c.post('/api/auth/guest').raise_for_status()
        raw='\n\n'.join(lines).encode()
        body={'voice':'local:af_heart','language':'en-US','speed':1.0,'chapter':0}
        ids=[c.post('/api/books',files={'file':(f'story{i}.txt',raw+str(i).encode())}).json()['book_id'] for i in range(2)]
        for idx in [0,1,1]:
            url=f'/api/books/{ids[idx]}/preload'
            start=time.perf_counter()
            c.post(url,json=body).raise_for_status()
            while time.perf_counter()-start<180:
                job=c.get(url).json()['job']
                if job['status'] in ('complete','failed'):break
                time.sleep(.05)
            assert job['status']=='complete' and job['completed']==4,job
            print(round(time.perf_counter()-start,3),'seconds',job['bytes_generated'],'new bytes',flush=True)
        local_speech.narrator.close()
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:run(folder)
