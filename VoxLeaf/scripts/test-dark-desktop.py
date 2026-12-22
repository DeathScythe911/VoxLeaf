import sys,os,tempfile,pathlib
sys.path.insert(0,os.getcwd())
os.environ.setdefault('LOCAL_SPEECH_MODEL_DIR',str(pathlib.Path('data/models').resolve()))
os.environ['AUDIO_COMPRESSION']='wav'
js=r"""(async()=>{
 const wait=ms=>new Promise(res=>setTimeout(res,ms));
 await wait(600); await startGuest();await wait(400);
 const assert=(b,t)=>{if(!b)throw Error(t)};
 const mode=$('#quick-mode'),settings=$('#dark-mode');
 const theme=$('#theme-select');
 theme.value='sepia';theme.dispatchEvent(new Event('change'));
 mode.click();assert(settings.checked&&theme.value==='matched','default');
 go('settings');await wait(250);
 let colors=new Set();
 for(const b of $$('#night-picker button')){
   b.click();
   colors.add(getComputedStyle($('#app-shell')).backgroundColor);
   assert(b.getAttribute('aria-pressed')==='true'&&b.offsetWidth,'palette');
 }
 assert(colors.size===5,'distinct night palettes '+JSON.stringify([...colors]));
 settings.click();assert(theme.value==='sepia'&&!document.documentElement.dataset.night,'restore');
 settings.click();assert(document.documentElement.dataset.night==='black','restore black');
 $('#night-picker button[data-key=iris]').click();
 assert(localStorage.voxleaf_night==='iris','save');
 $('#night-picker').scrollIntoView({block:'center',behavior:'instant'});await wait(2900);window.shot='settings';await wait(900);window.shot='';
 go('library');window.scrollTo({top:0,behavior:'instant'});await wait(350);window.shot='library';await wait(1000);window.shot='';await wait(300);
 const form=new FormData();form.append('file',new File(['Chapter 1\n\nHere is the first part of the story.\n\nChapter 2\n\nThe sun was setting when we got back to the house.'], 'test.txt'));
 const r=await api('/api/books',{method:'POST',form});await openBook(r.book_id);await wait(400);
 const select=$('#reader-chapter-select');select.value='1';await select.onchange({target:select});await wait(300);
 let a=$('#reader-preload-chapter'), b=$('#reader-preload-start');
 if(a.disabled||!a.offsetWidth||a.offsetTop!==b.offsetTop||a.offsetLeft>=b.offsetLeft)throw Error('buttons or layout');
 assert($('#reading-paper').classList.contains('matched'),'paper');
 window.shot='reader';await wait(900);window.shot='';
 a.click();await wait(500);
 for(let i=0;i<80;i++){
 let status=$('#reader-preload-status').textContent;
 if(status.includes('Ready')){
 const job=(await api('/api/books/'+r.book_id+'/preload')).job;
 if(job.chapter!==1||job.total!==1)throw Error(JSON.stringify(job));
 $('#player-play').click();await wait(650);
 const t=$('#audio-element').currentTime;
 mode.click();mode.click();await wait(400);
 assert(t>0&&$('#audio-element').currentTime>t,'playback uninterrupted');
 window.out=status+' time='+$('#audio-element').currentTime;return;
 }
 if(status.includes('failed'))throw Error(status);
 await wait(500);
 }
 throw Error($('#reader-preload-status').textContent)
})().catch(e=>window.out=e.toString());"""
p=pathlib.Path('voxleaf/desktop.py').resolve()
s=p.read_text()
s=s[:s.index('                page.runJavaScript(')]+'''                def done(value):
                    if value:
                        print(value,flush=True)
                        qt_app.exit(0 if 'Ready' in value and float(value.split('time=')[-1])>0 else 1)
                    else: QTimer.singleShot(500,poll)
                def poll():
                    page.runJavaScript("window.out||''",0,done)
                page.runJavaScript(js)
                poll()
'''+s[s.index('            view.loadFinished.connect'):]
s=s.replace('20000, lambda','50000, lambda')
if __name__=="__main__":
 tmp=tempfile.TemporaryDirectory()
 d=tmp.name
 sys.argv=['qtcheck','--smoke-test','--data-dir',d]
 exec(compile(s,str(p),'exec'),dict(__file__=str(p),__name__='__main__',__package__='voxleaf',js=js))
