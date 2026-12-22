import psutil,asyncio,time,sys,os
os.environ["APP_ENV"]="desktop"
sys.path.insert(0,os.getcwd())
from voxleaf.local_speech import local_speech as s
def mem():
 p=psutil.Process()
 print(round(sum(i.memory_info().rss for i in [p]+p.children(recursive=True))/1048576,1),flush=True)
async def run():
 if hasattr(s,'narrator'):s.narrator.idle=2
 print(len(await s.voices()),'voices');mem()
 for i in range(3):
  t=time.time()
  wav=await s.synthesize("Welcome to the library. Today we're going to read an exciting story together.",'local:af_heart','en-US')
  print(len(wav),round(time.time()-t,2));mem()
 await asyncio.sleep(5);mem()
if __name__=='__main__':asyncio.run(run())
