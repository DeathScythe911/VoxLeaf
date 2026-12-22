import sys,os,tempfile,pathlib
sys.path.insert(0,os.getcwd())
os.environ.setdefault('LOCAL_SPEECH_MODEL_DIR',str(pathlib.Path('data/models').resolve()))
os.environ['AUDIO_COMPRESSION']='wav'
js=r"""(async()=>{
 const wait=ms=>new Promise(res=>setTimeout(res,ms));
 await wait(600); await startGuest();await wait(400);
 const assert=(b,t)=>{if(!b)throw Error(t)};
 assert(document.documentElement.dataset.studioReady==='1.4.2' && $('#studio-library-tools .studio-version').offsetWidth,'version');
 Studio.put('onlineCovers',false);
 $('[data-nav="discover"]').click();await wait(450);
 assert($('.dc-card')?.offsetWidth,'discover open');
 if(window.coverTest){
   $('#night-picker button[data-key=iris]').click();if(!document.documentElement.dataset.night)$('#quick-mode').click();
   $('.dc-find input').value='onyx';$('.dc-find button').click();
   for(let i=0;i<200&&$$('.dc-card').length<5;i++)await wait(150);
   assert($$('.dc-card').length>=5,'live search');
   const switches=$$('.dc-filters input[type=checkbox]');
   assert(!$('.dc-face img'),'covers off');
   switches.at(-1).click();
   for(let i=0;i<420&&$$('.dc-covered').length<5;i++)await wait(180);
   const cards=$$('.dc-card').slice(0,5);
   await wait(500);
   window.out='covers';await wait(900);
   for(const card of cards){
     const im=card.querySelector('.dc-covered img');
     assert(im&&im.naturalWidth>12&&getComputedStyle(im).opacity==='1','missing cover '+card.querySelector('.dc-title').textContent);
   }
   window.out='PASS';return;
 }
 $('.dc-heart').click();$('#wish-nav').click();assert($$('.dc-card').length===1,'wishlist');
 $('.dc-title').click();assert($('#tools').innerText.includes('Project Gutenberg'),'sources');
 const testSearch=async(expected)=>{
   const picker=$('.dc-z-row select');
   for(const host of ['z-lib.sk','z-library.im','z-library.sk','z-lib.fm']){
   picker.value=host;picker.dispatchEvent(new Event('change'));
   window.sourceProbe='';
   $('.dc-z-search').click();
   for(let i=0;i<50&&!window.sourceProbe;i++)await wait(100);
   assert(window.sourceProbe==='https://'+host+'/s/'+encodeURIComponent(expected),'Z-Library search '+window.sourceProbe);
   assert($('#tools').open,'source panel stays open');
   }
   $('#tools').close();
 };
 await testSearch('Pride and Prejudice Jane Austen');
 const wishes=Studio.get('wishlist',[]);
 Studio.put('wishlist',[{key:'OL123W',title:'Café & Tea #2 / 100%?',author:'Ana López',summary:'Test'}]);
 $('#wish-nav').click();$('.dc-title').click();
 assert($('.dc-z-row select').value==='z-lib.fm','remember selected domain');
 await testSearch('Café & Tea #2 / 100%? Ana López');
 Studio.put('wishlist',wishes);
 $('.dc-filters select').value='local';$('.dc-find input').value='Pride and Prejudice';
 $('.dc-find button').click();
 for(let i=0;i<80&&!$('.dc-card');i++)await wait(100);
 assert($('.dc-title')?.textContent==='Pride and Prejudice','offline title');
 if(window.liveDiscover){
   $('.dc-get').click();
   $('.discovery-detail .primary').click();
   for(let i=0;i<450&&!state.books.some(b=>b.title.includes('Pride and Prejudice'));i++)await wait(200);
   assert(state.books.some(b=>b.title.includes('Pride and Prejudice')),'live download '+$('#tools').innerText);
   $('#tools').close();
   const imported=state.books.find(b=>b.title.includes('Pride and Prejudice'));
   await openBook(imported.id);await wait(400);assert(state.chapter.segments.length,'downloaded chapters');
   go('discover');
 } 
 $('.dc-tabs button').click();await wait(2800);
 window.out='discover';await wait(800);
 await size(680,600);
 assert($('.dc-find').scrollWidth<=$('.dc-find').clientWidth+1&&document.body.scrollWidth<=innerWidth,'discover narrow');
 await size(1220,820);
 if(window.folderTest){
   const folder=await api('/api/discover/folder');
   window.out='fixture '+folder.path;await wait(900);
   Studio.put('inboxEnabled',true);await Discover.scan();
   for(let i=0;i<150&&!state.books.some(b=>b.title.includes('Pride and Prejudice'));i++)await wait(100);
   assert(state.books.some(b=>b.title.includes('Pride and Prejudice')),'folder import');
   await Discover.scan();assert(state.books.length===2,'no duplicate');Studio.put('inboxEnabled',false);
 }
 go('library');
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
 const r=await api('/api/books',{method:'POST',form});await loadLibrary();
 const sample=state.books.find(b=>b.id===r.book_id);
 const tools=$('#studio-library-tools');
 const oldTitle=sample.title;
 Object.assign(sample,{title:'Worm',progress_seconds:20,progress_percent:10});
 renderLibrary();
 await size(1480,820);
 for (const width of [1024,730,545,350]) {
   tools.style.width=width+'px';
   tools.scrollIntoView({block:'center',behavior:'instant'});
   await wait(400);
   const rect=tools.getBoundingClientRect();
   if(width===1024){
     window.out='books '+[rect.x,rect.y,rect.width,rect.height].map(Math.round).join(' ');
     await wait(500);
     assert(rect.height<160,'tall toolbar '+rect.height);
   }
   assert(tools.scrollWidth<=width+1,'overflow '+width+' '+tools.scrollWidth);
   $('#book-more summary').click();
   assert($('#create-shelf').offsetWidth&&$('#book-menu').getBoundingClientRect().left>=0,'menu '+width);
   document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
   assert(!$('#book-more').open,'escape');
   sample.title='A very long title '.repeat(14);
   renderLibrary();
   assert(tools.scrollWidth<=width+1,'long book '+width);
 }
 tools.style.width='';
 $('#book-layout').click();assert($('#library-grid').classList.contains('rows'),'list');
 $('#book-layout').click();
 $('#book-more summary').click();$('#book-menu button:nth-child(3)').click();
 assert(!$('#book-more').open&&$('.shelf-row button'),'select');
 $('.shelf-row button').click();
 sample.title=oldTitle;
 await size(1220,820);
 await openBook(r.book_id);await wait(400);
 $('#voice-query').value='heart';searchReader();$('#voice-hits button').click();
 assert(state.voice==='local:af_heart','voice');
 Studio.tools();await wait(550);window.out='toolshot';await wait(550);assert($('#tools').open,'tools');await Studio.sound();assert($('#tools').innerText.includes('Compress new audio'),'compression');$('#tools').close();
 Studio.reading();$('#tools input[type=checkbox]').click();assert($('.reading-content').classList.contains('pages'),'pages');$('#tools input[type=checkbox]').click();$('#tools').close();
 await Studio.storage();assert($('#tools').innerText.includes('Queue range'),'queue');$('#tools').close();
 Studio.journal();$('#tools').close();
 await runVoiceCommand('sleep thirty minutes');assert(state.sleepTimeout,'timer');sleepTimer(0);
 if(window.layoutOnly){await loadChapter(1,true);await wait(400)}else{
 const el=$('#audio-element');
 const until=async(fn,n)=>{for(let i=0;i<180;i++){if(fn())return;await wait(200)}throw Error(n+' '+$('#player-status').textContent)};
 await playCurrent();
 await until(()=>state.chapterNumber===0 && el.currentTime>.05,'first audio');
 assert(state.ticks?.length,'timed recording');await until(()=>state.chapterNumber===1&&el.currentTime>.12,'continuous playback');
 pausePlayback();await saveProgress();const chosenId=state.book.id;
 const stopped=el.currentTime;await addBookmark('Real listen');await openBook(chosenId);assert(state.chapterNumber===1&&Math.abs(stopped-state.resumeSeconds)<.3,'resume point');
 await runVoiceCommand('play chapter two.');assert(state.chapterNumber===1,'chapter jump');
 }
 stopPlayback();
 await Ease.refresh();assert(+$('#player-seek').max>2,'chapter duration');
 const seconds=+$('#player-seek').max;
 await Ease.seek(seconds*.7);assert(state.segmentNumber>0,'chapter seek');
 Ease.preview(seconds*.3);assert(!$('#seek-preview').hidden,'hover');
 $('#seek-preview').hidden=true;
 await Ease.seek(0);assert(state.segmentNumber===0,'chapter start');
 let speed=$('#reader-speed');speed.value=1.5;speed.dispatchEvent(new Event('input'));assert(Ease.sourceSpeed()===1&&document.querySelector('audio#audio-element').playbackRate===1.5,'instant speed');
 speed.value=1;speed.dispatchEvent(new Event('input'));
 $('#fold-studio').click();assert(!$('#listening-studio').offsetWidth,'fold');$('#fold-studio').click();
 Ease.settings();assert($('#tools').innerText.includes('Keyboard shortcuts'),'preferences');$('#tools').close();
 await Ease.manager();assert($('#tools').innerText.includes('Pause all'),'manager');$('#tools').close();
 await Ease.story();assert($('#tools').innerText.includes('Names encountered'),'story');$('#tools').close();
 const dock=$('#listening-studio'),player=$('#player-bar');
 const rect=node=>node.getBoundingClientRect();
 assert(player.contains($('#immerse'))&&!$('.reader-top-actions #immerse'),'fullscreen placement');
 async function size(w,h){window.out='resize '+w+' '+h;await wait(700);assert(innerWidth===w,'resize '+innerWidth)}
 for(const [w,h] of [[1220,820],[1024,600]]){
   await size(w,h);
   for(const y of [380,550]){
     scrollTo({top:y,behavior:'instant'});await wait(200);
     assert(Math.abs(rect(dock).top-16)<2,'sticky '+w+' '+rect(dock).top+' y='+scrollY);
     assert(rect(dock).bottom<rect(player).top,'panel overlaps player');
     assert(rect($('#immerse')).right<=w && rect($('#immerse')).left>rect($('.player-main')).right,'player width');
   }
   dock.scrollTop=100000;await wait(100);assert(dock.scrollTop>0 && rect(dock.lastElementChild).bottom<=rect(dock).bottom+1,'bottom controls');
   dock.scrollTop=0;
 }
 await size(680,560);assert(!dock.offsetWidth,'compact');
 $('#studio-toggle').click();await wait(120);
 assert(dock.offsetWidth&&rect(dock).bottom<rect(player).top,'compact open');
 $('#studio-toggle').click();assert(!dock.offsetWidth,'compact close');
 await size(1220,820);scrollTo({top:480,behavior:'instant'});await wait(350);
 window.out='dockshot';await wait(500);
 const box=$('#immerse').getBoundingClientRect();
 window.out='click '+(box.x+10)+' '+(box.y+10);
 for(let i=0;i<40&&!document.fullscreenElement;i++)await wait(200);await wait(350);
 assert(document.fullscreenElement&&$('.sidebar').offsetWidth===0&&$('#leave-focus').offsetWidth&&$('#player-play').offsetWidth,'fullscreen '+document.fullscreenElement);
 const pick=$('#reading-width');
 assert(pick.value==='80','default');
 const results=[];
 for(const v of ['30','47','100','80']){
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
if '--layout-only' in sys.argv:
    os.environ['HF_HUB_OFFLINE']='1'
    os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
    os.environ['QTWEBENGINE_CHROMIUM_FLAGS']=os.environ.get('QTWEBENGINE_CHROMIUM_FLAGS','')+' --disable-background-networking --disable-component-update --disable-sync --disable-domain-reliability --host-resolver-rules="MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1"'
    js='window.layoutOnly=true;'+js
if '--cover-test' in sys.argv:js='window.coverTest=true;'+js
if '--live-discover' in sys.argv:js='window.liveDiscover=true;'+js
if '--folder-test' in sys.argv:js='window.folderTest=true;'+js
p=pathlib.Path('voxleaf/desktop.py').resolve()
s=p.read_text()
# Capture the actual Qt browser handoff without opening a third-party site.
s=s.replace('QDesktopServices.openUrl(QUrl(target))', '''page.runJavaScript("window.sourceProbe="+__import__('json').dumps(bytes(QUrl(target).toEncoded()).decode('ascii')))''')
s=s[:s.index('                page.runJavaScript(',s.index('def check_page('))]+'''                view.loadFinished.disconnect(check_page)
                def done(value):
                    from PySide6.QtTest import QTest
                    from PySide6.QtCore import QPoint,Qt
                    if value.startswith('click '):
                        _,x,y=value.split()
                        page.runJavaScript("window.out=''")
                        QTest.mouseClick(view.focusProxy(), Qt.LeftButton,Qt.NoModifier,QPoint(int(float(x)),int(float(y))))
                    elif value.startswith('resize '):
                        _,w,h=value.split()
                        view.resize(int(w),int(h))
                        page.runJavaScript("window.out=''")
                    elif value=='covers':
                        view.grab().save('../VoxLeaf-Onyx.png')
                        page.runJavaScript("window.out=''")
                    elif value=='discover':
                        view.grab().save('../VoxLeaf-Discover.png')
                        page.runJavaScript("window.out=''")
                    elif value.startswith('fixture '):
                        folder=Path(value[8:]).resolve()
                        assert folder.parent==Path(data).resolve()/'Imports'
                        dest=folder/'test.epub'
                        dest.write_bytes(Path('../sample14.epub').read_bytes())
                        os.utime(dest,(100000,100000))
                        page.runJavaScript("window.out=''")
                    elif value.startswith('books '):
                        x,y,w,h=map(int,value.split()[1:])
                        from PySide6.QtCore import QRect
                        view.grab(QRect(x-18,y-16,w+36,h+32)).save('../VoxLeaf-Bookshelf.png')
                        page.runJavaScript("window.out=''")
                    elif value=='dockshot':
                        view.grab().save('../Studio-1.4.2-Reader.png')
                        page.runJavaScript("window.out=''")
                    elif value=='toolshot':
                        view.grab().save('../tools.png')
                        page.runJavaScript("window.out=''")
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
s=s.replace('20000, lambda','145000, lambda')
if __name__=="__main__":
 tmp=tempfile.TemporaryDirectory()
 d=tmp.name
 sys.argv=['qtcheck','--smoke-test','--data-dir',d]
 exec(compile(s,str(p),'exec'),dict(__file__=str(p),__name__='__main__',__package__='voxleaf',js=js))
