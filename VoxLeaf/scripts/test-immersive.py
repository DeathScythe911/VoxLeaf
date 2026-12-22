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
 $('#shuffle-theme').click();const dark=$('#tone-a').value;
 mode.click();$('#shuffle-theme').click();const light=$('#tone-a').value;
 mode.click();assert($('#tone-a').value===dark&&$('#use-design').checked,'save dark');
 mode.click();assert($('#tone-a').value===light,'save light');mode.click();
 go('voices');$('#studio-query').value='heart';renderStudio();assert($$('.voice-card').length===1,'studio');
 assert(chapterRequest('Play chapter twenty-three.',[])===22,'number');
 assert(chapterRequest('go to chapter called The Storm',[{title:'The Storm'}])===0,'title');
 go('library');
 const form=new FormData();form.append('file',new File(['Chapter 1\n\nHere is the first part of the story.\n\nChapter 2\n\nThe sun was setting when we got back to the house.'], 'test.txt'));
 const r=await api('/api/books',{method:'POST',form});await openBook(r.book_id);await wait(400);
 $('#voice-query').value='heart';searchReader();$('#voice-hits button').click();
 assert(state.voice==='local:af_heart','voice');
 await runVoiceCommand('play chapter two.');assert(state.chapterNumber===1,'chapter jump');
 $('#immerse').scrollIntoView({behavior:'instant',block:'center'});await wait(300);
 const box=$('#immerse').getBoundingClientRect();
 window.out='click '+(box.x+10)+' '+(box.y+10);
 await wait(2000);
 assert(document.fullscreenElement&&$('.sidebar').offsetWidth===0&&$('#leave-focus').offsetWidth&&$('#player-play').offsetWidth,'fullscreen '+document.fullscreenElement);
 window.out='native';await wait(900);
 $('#leave-focus').click();await wait(600);
 assert(!document.fullscreenElement&&$('#immerse').offsetWidth,'exit');
 window.out='PASS';
})().catch(e=>window.out=e.toString());"""
p=pathlib.Path('voxleaf/desktop.py').resolve()
s=p.read_text()
s=s[:s.index('                page.runJavaScript(')]+'''                def done(value):
                    from PySide6.QtTest import QTest
                    from PySide6.QtCore import QPoint,Qt
                    if value.startswith('click '):
                        _,x,y=value.split()
                        page.runJavaScript("window.out=''")
                        QTest.mouseClick(view.focusProxy(), Qt.LeftButton,Qt.NoModifier,QPoint(int(float(x)),int(float(y))))
                    elif value=='native':
                        assert view.isFullScreen()
                        print("Native fullscreen verified",flush=True)
                        page.runJavaScript("window.out=''")
                    elif value:
                        print(value,flush=True)
                        qt_app.exit(0 if value=='PASS' else 1)
                        return
                    QTimer.singleShot(200,poll)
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
