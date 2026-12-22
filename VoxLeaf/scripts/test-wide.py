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
 $('#night-picker button[data-key=iris]').click(); go('voices');$('#studio-query').value='heart';renderStudio();assert($$('.voice-card').length===1,'studio');
 assert(chapterRequest('Play chapter twenty-three.',[])===22,'number');
 assert(chapterRequest('go to chapter called The Storm',[{title:'The Storm'}])===0,'title');
 go('library');
 const form=new FormData();form.append('file',new File(['Chapter 1\n\nHere is the first part of the story.\n\nChapter 2\n\nThe sun was setting when we got back to the house. For a moment we stood at the gate, listening to the loose shutter knock against the wall. Someone had left a lamp burning in the upstairs window.\n\n“Did you give anyone a key?” I asked.\n\nMara shook her head. She put down her suitcase and took a small brass key from the pocket of her coat. The piece of blue string I had tied through it on the day we left was still there.\n\nWe followed the narrow path around the house. The garden had grown wild over the summer, and the mint brushed against our knees as we walked. From the kitchen came the sound of a teaspoon tapping the rim of a cup.\n\nI knew that sound. Three quick taps, a pause, then a fourth. My father had stirred his tea that way every morning for as long as I could remember.\n\nMara reached for the door before I could stop her. It swung open easily, letting a warm square of light fall across the steps. On the table stood two cups, a folded newspaper and an envelope with my name written across the front.\n\nThe kitchen was empty. Beyond the open window a bicycle bell rang twice, and a boy in a yellow jacket turned the corner at the bottom of the lane.\n\nI picked up the envelope. Inside was a photograph of the three of us on the beach, taken the week before the storm. I turned it over and read the date again.\n\n“Look at the boat,” Mara said.\n\nAt first I could see only the pale line of the horizon. Then I saw the little red sail just above my shoulder.'], 'test.txt'));
 const r=await api('/api/books',{method:'POST',form});await openBook(r.book_id);await wait(400);
 $('#voice-query').value='heart';searchReader();$('#voice-hits button').click();
 assert(state.voice==='local:af_heart','voice');
 await runVoiceCommand('play chapter two.');assert(state.chapterNumber===1,'chapter jump');
 $('#immerse').scrollIntoView({behavior:'instant',block:'center'});await wait(300);
 const box=$('#immerse').getBoundingClientRect();
 window.out='click '+(box.x+10)+' '+(box.y+10);
 await wait(2000);
 assert(document.fullscreenElement&&$('.sidebar').offsetWidth===0&&$('#leave-focus').offsetWidth&&$('#player-play').offsetWidth,'fullscreen '+document.fullscreenElement);
 const pick=$('#reading-width');
 assert(pick.value==='80','default');
 const results=[];
 for(const v of ['40','60','95','80']){
   pick.value=v;pick.dispatchEvent(new Event('change'));
   const percent=100*$('.reading-content').offsetWidth/$('#reading-paper').clientWidth;
   assert(Math.abs(percent-Number(v))<.3,'wrong width '+percent);
   results.push(percent.toFixed(1));
 }
 assert(localStorage.voxleaf_full_width==='80','saved width');
 document.dispatchEvent(new PointerEvent('pointermove'));
 window.out='native';await wait(3700);
 assert(getComputedStyle($('#player-bar')).opacity==='0','auto hide');
 window.out='hidden';await wait(750);
 document.dispatchEvent(new PointerEvent('pointermove'));await wait(400);
 assert(getComputedStyle($('#player-bar')).opacity==='1','show');
 window.out='wide';await wait(700);
 
 $('#leave-focus').click();await wait(600);
 assert(!document.fullscreenElement&&$('#immerse').offsetWidth,'exit');
 assert(!document.documentElement.classList.contains('player-idle'),'stuck hidden');window.out='PASS';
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
                    elif value in ('native','hidden','wide'):
                        assert view.isFullScreen()
                        print("Native fullscreen verified",view.size(),flush=True)
                        view.grab().save('../VoxLeaf-'+value+'.png')
                        page.runJavaScript("JSON.stringify([innerWidth,innerHeight,document.querySelector('.reading-content').getBoundingClientRect().width])",0,lambda val:print(val,flush=True))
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
