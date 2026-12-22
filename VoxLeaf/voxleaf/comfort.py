"""Desktop resource policy and on-demand extractive reading aids."""
import re, os, time, threading, sys
from collections import Counter
from functools import lru_cache
try:
    import psutil
except ImportError:
    psutil=None

@lru_cache(maxsize=1)
def providers():
    if 'onnxruntime' in sys.modules:
        import onnxruntime as ort
        return ort.get_available_providers()
    import importlib.util
    return ['CPUExecutionProvider'] if importlib.util.find_spec('onnxruntime') else []

def resources(speech):
    if not psutil:return dict(available=False,battery=False)
    mem=psutil.virtual_memory()
    try:battery=psutil.sensors_battery()
    except (AttributeError,OSError):battery=None
    low=mem.percent>=85 or mem.available<900*1024**2
    proc=psutil.Process()
    rss=0
    for p in [proc,*proc.children(recursive=True)]:
        try:rss+=p.memory_info().rss
        except psutil.Error:pass
    gpu=any(p in providers() for p in ('DmlExecutionProvider','CUDAExecutionProvider'))
    return dict(available=True,low=low,battery=bool(battery and not battery.power_plugged),
                cpu=psutil.cpu_percent(),cores=os.cpu_count(),ram=mem.percent,rss=rss,
                profile='Eco' if low or (os.cpu_count() or 1)<4 else 'GPU' if gpu else 'Balanced',
                gpu=gpu,model=bool(speech.narrator.process))

def conserve(speech):
    if not psutil:return
    mem=psutil.virtual_memory()
    low=mem.percent>=85 or mem.available<900*1024**2
    for w,normal in ((speech.narrator,90),(speech.microphone,20)):
        w.idle=8 if low else normal
        if low and w.lock.acquire(False):
            try:
                if w.timer and time.monotonic()-getattr(w,'last_used',0)>8:w.close()
            finally:w.lock.release()

def insights(rows):
    # Only completed passages in the caller's selected range enter the analysis.
    sentences=[]
    names={}
    ignore=set('The There Then They Their This That These What When Where Why Who And But With Without Well His Her She You Not One Now After Before From Into Have Just Chapter Some While Each Finally Could Would Should Once Here That'.split())
    for row in rows:
        for text in re.split(r'(?<=[.!?])\s+',row['text']):
            for word in set(re.findall(r"\b[A-Z][a-z]{2,24}\b",text)):
                if word not in ignore:
                    entry=names.setdefault(word,dict(name=word,count=0,first=row['chapter'],example=text[:220]))
                    entry['count']+=1
            if 35<len(text)<370:sentences.append((row['chapter'],text))
    def tokens(s):return re.findall(r'\b[a-z]{5,}\b',s.lower())
    freq=Counter(w for _,s in sentences[-160:] for w in tokens(s))
    def rank(i):
        words=tokens(sentences[i][1])
        return sum(freq[w] for w in set(words))/(1+len(words))**.65
    indices=sorted(range(max(0,len(sentences)-160),len(sentences)),key=rank,reverse=True)[:5]
    return dict(recap=[sentences[i] for i in sorted(indices)],
                names=sorted((v for v in names.values() if v['count']>=2),key=lambda v:-v['count'])[:36])
