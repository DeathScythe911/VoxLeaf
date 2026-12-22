import runpy
import pathlib
import sys
import urllib.request
import io
import hashlib
import json

def test_reuse_valid_and_repair_missing_or_damaged(tmp_path, monkeypatch):
    source=pathlib.Path(__file__).resolve().parents[1]/'scripts'
    scripts=tmp_path/'scripts'
    scripts.mkdir()
    script=scripts/'download-local-models.py'
    script.write_bytes((source/script.name).read_bytes())
    names=['config.json','model.bin','tokenizer.json','vocabulary.txt']
    data={n:n.encode() for n in names}
    (scripts/'model-checksums.json').write_text(json.dumps({n:hashlib.sha256(v).hexdigest() for n,v in data.items()}))
    folder=tmp_path/'models'/'whisper-base'
    folder.mkdir(parents=True)
    for n in names:(folder/n).write_bytes(data[n])
    got=[]
    def download(request,**kwargs):
        name=request.full_url.split('/')[-1]
        got.append(name)
        return io.BytesIO(data[name])
    monkeypatch.setattr(urllib.request,'urlopen',download)
    monkeypatch.setenv('LOCAL_SPEECH_MODEL_DIR',str(folder.parent))
    monkeypatch.setattr(sys,'argv',[str(script),'--skip-tts'])
    setup=runpy.run_path(str(script))['main']
    setup()
    assert not got
    (folder/'config.json').unlink()
    (folder/'tokenizer.json').write_bytes(b'damaged')
    setup()
    assert set(got)=={'config.json','tokenizer.json'} and len(got)==2
    got.clear()
    setup()
    assert not got
