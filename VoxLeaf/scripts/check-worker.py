"""Run from project root with desktop models installed."""
import os, sys, asyncio
os.environ["APP_ENV"]="desktop"
sys.path.insert(0, os.getcwd())
from voxleaf.local_speech import local_speech as s

async def check():
    s.narrator.idle=s.microphone.idle=1
    text="Welcome to the library. Today we are going to read a story."
    data=await s.synthesize(text,"local:af_heart","en-US")
    transcript=await s.recognize(data)
    print(transcript)
    assert "library" in transcript.lower()
    await asyncio.sleep(4)
    assert s.narrator.process is s.microphone.process is None
    again=await s.synthesize(text,"local:af_heart","en-US")
    # Neural synthesis can vary between sessions. Verify actual decoded speech.
    print(len(data), len(again))
    assert again.startswith(b"RIFF") and abs(len(data)-len(again))<0.1*len(data)
    repeat=await s.recognize(again)
    print(repeat)
    assert repeat.lower().strip(".") == text.lower().strip(".")
    s.microphone.close()
    s.narrator.close()
    print("Worker release, recognition and repeat narration passed.")

if __name__=="__main__":
    asyncio.run(check())
