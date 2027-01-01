'use strict';

const safeStorage = {getItem(key) { try { return window.localStorage.getItem(key); } catch { return null; } }, setItem(key, value) { try { window.localStorage.setItem(key,value); } catch {} }};
const $ = (selector, root=document) => root.querySelector(selector);
const $$ = (selector, root=document) => [...root.querySelectorAll(selector)];
const state = {
  revisions: {}, conflicts: new Set(), chapterAhead: new Map(),
  config: null, user: null, books: [], voices: [], deviceVoices: [],
  book: null, chapters: [], chapter: null, chapterNumber: 0, segmentNumber: 0,
  voice: '', language: 'en-US', speed: 1, pitch: 0, theme: 'paper', fontSize: 19,
  selectedFile: null, uploadBusy: false, playing: false, paused: false, busy: false,
  playbackType: '', blobUrl: null, generation: 0, previewAudio: null,
  sleepTimeout: null, saveTimer: null, voiceRecording: false, lastView: 'library',
  resumeSeconds: 0, progressQueue: Promise.resolve(), lastAutoSave: 0,
  audioAhead: new Map(), audioAheadVersion: 0, preloadPoll: null
};
const languageNames = {en:'English',es:'Spanish',fr:'French',de:'German',pt:'Portuguese',it:'Italian',ja:'Japanese',zh:'Chinese',ko:'Korean',hi:'Hindi',ar:'Arabic',ru:'Russian',nl:'Dutch',pl:'Polish',tr:'Turkish',id:'Indonesian',vi:'Vietnamese',ta:'Tamil'};
const palettes = [
  ['#f3c6a4','#6f4b3d','#3c4035'],['#a7b9a1','#203d3d','#eff1cf'],['#b3c8d3','#374c62','#f2eccb'],
  ['#d3ad91','#683b4a','#f8dfb9'],['#bfcda8','#537c56','#1f3b2b'],['#c1adcc','#4f4063','#f1ead9'],
  ['#ebc688','#a06140','#423328'],['#7aada9','#235354','#d8f0de']
];

function escapeHtml(value) { return String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function toast(msg, type='info') {
  const box = document.createElement('div'); box.className='toast '+type; box.textContent=msg;
  $('#toast-stack').append(box); setTimeout(()=>box.remove(),5400);
}
function fmtTime(t) { if (!Number.isFinite(t) || t<0) return '--:--'; const n=Math.floor(t); return String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0'); }
function fmtBytes(bytes) { return bytes>=1048576?(bytes/1048576).toFixed(1)+' MB':Math.ceil(bytes/1024)+' KB'; }
function langLabel(code) {
  try { const dn = new Intl.DisplayNames(['en'],{type:'language'}); return `${dn.of(code.split('-')[0]) || code} (${code})`; }
  catch { return `${languageNames[code.split('-')[0]] || code} (${code})`; }
}
async function api(path, {method='GET',json,form,blob=false}={}) {
  const options = {method,credentials:'same-origin',headers:{}};
  if (json !== undefined){options.headers['Content-Type']='application/json';options.body=JSON.stringify(json);}
  if (form) options.body=form;
  let r; try { r=await fetch(path,options); } catch { throw new Error('Could not connect to the server.'); }
  if (!r.ok) {
    let error = `Request failed (${r.status}).`;
    try { const body=await r.json(); error = typeof body.detail==='string' ? body.detail : error; } catch {}
    if (r.status===401 && state.user) { state.user=null; showPublic(); }
    throw new Error(error);
  }
  if(blob){let data=await r.blob();data.ticks=JSON.parse(r.headers.get('X-Word-Times')||'[]');return data}
  return r.json();
}
function icon(name) { return `<svg class="icon" aria-hidden="true"><use href="#ic-${name}"></use></svg>`; }
function coverScheme(book) { const hash=[...(book.title||'V')].reduce((a,c)=>a+c.charCodeAt(0),0); return palettes[hash%palettes.length]; }
function nameInitial(book) { return (book.title||'V').charAt(0).toUpperCase(); }
function releaseBook(){
  Ease.release();Studio.release();
  if(document.fullscreenElement)document.exitFullscreen();
  clearTimeout(state.preloadPoll);
  state.book=null;
  state.chapter=null;
  state.chapters=[];
  state.chapterAhead.clear();
  $('#book-search-panel')?.remove();
  for(const id of ['reading-chapter-content','reader-bookmark-list','reader-chapter-select']){
    document.getElementById(id)?.replaceChildren();
  }
}
function showPublic() {
  Discover.reset();
  stopPlayback(); $('#public-site').hidden=false; $('#app-shell').hidden=true;
  releaseBook(); history.replaceState({},'', '/');
}
function showApp() {
  Discover.start();
  $('#public-site').hidden=true; $('#app-shell').hidden=false;
  $('#profile-name').textContent=state.user.display_name;
  $('#profile-avatar').textContent=state.user.display_name.charAt(0).toUpperCase();
  $('#profile-plan').textContent=state.user.guest ? 'Guest library' : 'Personal library';
  const c=$('#cloud-indicator'); c.classList.toggle('connected', !!state.config.cloud_ready);
  c.querySelector('span:last-child').textContent=state.config.local_tts_ready?'Free local AI ready':state.config.cloud_ready?'Google Cloud configured':'Device voices available';
  loadLibrary().then(()=>Ease.restore()).catch(e=>toast(e.message,'error'));
  loadVoices().catch(e=>toast(e.message,'error'));
  const current=location.pathname;
  if (current.startsWith('/reader/')) openBook(current.split('/')[2],false);
  else go(['library','upload','voices','settings','discover'].includes(current.substring(1))?current.substring(1):'library',false);
}
const nightThemes=[
  ['forest','Night forest','#0c1512','#a6e5ad'],
  ['tide','Deep ocean','#0b1422','#7dd7ff'],
  ['iris','Moonlit iris','#171222','#ceb0ff'],
  ['ember','Ember glow','#1b1310','#ffba88'],
  ['black','Pure black','#000000','#e3e5ef']
];
const readerOptions=Array.from($('#theme-select').options,o=>[o.value,o.text]);
function readerKey(){return $('#dark-mode').checked?'voxleaf_night_reader':'voxleaf_reader_theme';}
function setMode(dark,choice){
  const [key,,base,accent]=nightThemes.find(t=>t[0]===choice)||nightThemes[0];
  const html=document.documentElement;
  $('#dark-mode').checked=dark;
  readDesign(dark);
  if(dark)html.dataset.night=key;else delete html.dataset.night;
  html.style.setProperty('--night-bg',base);
  html.style.setProperty('--glow',accent);
  $('meta[name="theme-color"]').content=dark?base:'#101b20';
  $('#quick-mode use').setAttribute('href',dark?'#ic-sun':'#ic-moon');
  $('#quick-mode').title=dark?'Switch to light mode':'Switch to dark mode';
  $('#quick-mode').setAttribute('aria-label',$('#quick-mode').title);
  $('#night-picker').hidden=!dark;
  $('#light-picker').hidden=$('#palette-sample').hidden=dark;
  $('#colour-row').hidden=dark||$('#app-palette').value!=='custom';
  for(const b of $$('#night-picker button'))b.setAttribute('aria-pressed',String(b.dataset.key===key));
  safeStorage.setItem('voxleaf_mode',dark?'dark':'light');
  safeStorage.setItem('voxleaf_night',key);
  const options=dark?[['matched','Match app'],...readerOptions.filter(([id])=>['dark','midnight'].includes(id))]:readerOptions;
  $('#theme-select').replaceChildren(...options.map(([id,title])=>new Option(title,id)));
  const saved=safeStorage.getItem(readerKey());
  state.theme=options.some(([id])=>id===saved)?saved:options[0][0];
  applyReadingTheme();
}
function setupMode(){
  for(const [key,title,base,accent] of nightThemes){
    const b=document.createElement('button');
    b.type='button';b.dataset.key=key;b.textContent=title;
    b.style.setProperty('--swatch',base);b.style.setProperty('--dot',accent);
    b.onclick=()=>{paintDesign(false);setMode(true,key);};
    $('#night-picker').append(b);
  }
  const toggle=on=>setMode(on,safeStorage.getItem('voxleaf_night'));
  $('#quick-mode').onclick=()=>toggle(!$('#dark-mode').checked);
  $('#dark-mode').onchange=e=>toggle(e.target.checked);
  toggle(safeStorage.getItem('voxleaf_mode')==='dark');
}
function applyPalette(){
  const name=$('#app-palette').value;
  const choices={ocean:'#168ec1',orchid:'#9960d3',sunset:'#e3673d',custom:$('#theme-colour').value};
  const root=$('#app-shell');
  root.dataset.palette=name;
  root.style.setProperty('--tint',choices[name]||'#76b941');
  $('#colour-row').hidden=name!=='custom';
  safeStorage.setItem('voxleaf_palette',name);
  safeStorage.setItem('voxleaf_colour',$('#theme-colour').value);
}
async function initialize(){
  $('#app-palette').value=safeStorage.getItem('voxleaf_palette')||'leaf';
  if(!$('#app-palette').value)$('#app-palette').value='leaf';
  $('#theme-colour').value=safeStorage.getItem('voxleaf_colour')||'#5295cc';
  $('#app-palette').onchange=()=>{paintDesign(false);applyPalette();};
  $('#theme-colour').oninput=()=>{paintDesign(false);applyPalette();};
  applyPalette();

  state.fontSize=Number(safeStorage.getItem('voxleaf_reader_font')||19);
  setupMode();
  $('#global-font-size').value=state.fontSize; $('#global-font-label').textContent=state.fontSize+'px';
  state.config=await api('/api/config');
  $('#uninstall-card').hidden=!state.config.can_uninstall;
  $('#upload-limit').textContent=`Maximum ${state.config.max_upload_mb} MB per file`;
  $('#auth-google').hidden=!state.config.google_sign_in;
  try { const me=await api('/api/me'); state.user=me.user; showApp(); }
  catch { showPublic(); if(location.search.includes('auth_error')) toast(new URLSearchParams(location.search).get('auth_error'),'error'); }
  if ('speechSynthesis' in window){
    refreshDeviceVoices(); window.speechSynthesis.addEventListener('voiceschanged', refreshDeviceVoices);
  }
  wireEvents();
}
function go(view, push=true) {
  if(!state.user) return openAuth('signup');
  if(view!=='reader' && state.book){stopPlayback();releaseBook();}
  $$('.app-view').forEach(v=>v.hidden=v.id!==`view-${view}`);
  $$('[data-nav]').forEach(btn=>btn.classList.toggle('active',btn.dataset.nav===view));
  $('#breadcrumb-current').textContent=({library:'Library',discover:'Discover books',upload:'Upload',voices:'Voice studio',settings:'Settings',reader:'Now reading'})[view]||'Library';
  if(view==='settings') renderSettings();
  if(view==='voices') renderStudio();
  if(view==='library') renderLibrary();
  if(view==='discover') Discover.open();
  if(view!=='reader') $('#player-bar').hidden=true;
  state.lastView=view; $('#sidebar').classList.remove('open');
  if(push && location.pathname!==`/${view}`) history.pushState({},'',`/${view}`);
  window.scrollTo(0,0);
}
function openAuth(tab='signup') {
  setAuthTab(tab); $('#auth-dialog').showModal();
}
function setAuthTab(tab) {
  const sign=tab==='signup';
  $('#tab-signup').classList.toggle('active',sign); $('#tab-login').classList.toggle('active',!sign);
  $('#name-field').hidden=!sign;
  $('#auth-title').textContent=sign?'Create your space.':'Welcome back.';
  $('#auth-desc').textContent=sign?'A personal library, a world of voices.':'Your stories are waiting right where you left them.';
  $('#auth-submit').innerHTML=(sign?'Create account ':'Log in ')+icon('arrow-right');
  $('#auth-password').autocomplete=sign?'new-password':'current-password';
  $('#auth-submit').dataset.mode=tab;
}
async function submitAuth() {
  const signup=$('#auth-submit').dataset.mode==='signup';
  const email=$('#auth-email').value.trim(), password=$('#auth-password').value;
  const name=$('#auth-name').value.trim();
  if(!email||!password||(signup&&!name)) return toast('Fill in all required fields.','error');
  const button=$('#auth-submit');button.disabled=true;
  try {
    const result=await api(signup?'/api/auth/register':'/api/auth/login',{method:'POST',json:signup?{email,password,name}:{email,password}});
    state.user=result.user;$('#auth-dialog').close();showApp();toast(`Welcome${signup?' to VoxLeaf':' back'}, ${state.user.display_name.split(' ')[0]}!`);
  }catch(e){toast(e.message,'error');}finally{button.disabled=false;}
}
async function startGuest() {
  const btn=$('#auth-guest'); btn.disabled=true;
  try {const result=await api('/api/auth/guest',{method:'POST'});state.user=result.user;if($('#auth-dialog').open)$('#auth-dialog').close();showApp();toast('Sample book added. Happy listening!');}
  catch(e){toast(e.message,'error');}finally{btn.disabled=false;}
}
async function loadLibrary(){ const owner=state.user;if(!owner)return;const data=await api('/api/books');if(state.user!==owner)return;state.books=data.books;renderLibrary(); }
function renderLibrary() {
  const query=$('#library-search').value.toLowerCase();
  const filtered=Studio.books(state.books.filter(b=>`${b.title} ${b.author||''}`.toLowerCase().includes(query)));
  $('#library-count').textContent=state.books.length;
  $('#library-empty').hidden=filtered.length>0;
  const grid=$('#library-grid'); grid.textContent='';
  filtered.forEach(book=>{
    const [bg,fg,text]=coverScheme(book);
    const card=document.createElement('button'); card.type='button';card.className='book-card';
    card.innerHTML=`<div class="book-cover" style="background:${bg};color:${fg}"><span class="cover-topline">VOXLEAF LIBRARY</span><span class="cover-symbol">${escapeHtml(nameInitial(book))}</span><span class="cover-name" style="color:${text}">${escapeHtml(book.title)}</span><span class="cover-author">${escapeHtml(book.author||'Your document')}</span></div><div class="book-details"><strong>${escapeHtml(book.title)}</strong><span>${escapeHtml(book.author||book.format.slice(1).toUpperCase()+' document')}</span><div class="book-progress"><span style="width:${Math.min(100,book.progress_percent||0)}%"></span></div><div class="book-card-foot"><span>${book.progress_percent||0}% complete</span><span>${book.chapter_count} chapter${book.chapter_count===1?'':'s'}</span></div></div>`;
    if (book.format === '.epub' || ['.pdf','.cbz','.cbr'].includes(book.format)) {
      const cover = card.querySelector('.book-cover');
      const image = document.createElement('img');
      image.alt = '';
      image.loading = 'lazy';
      image.decoding = 'async';
      image.style.visibility = 'hidden';
      Object.assign(image.style, {
        position: 'absolute', inset: '0', width: '100%', height: '100%',
        objectFit: 'contain', zIndex: '2',
        background: '#26382f',
      });
      image.addEventListener('load', () => { image.style.visibility = 'visible'; }, {once: true});
      image.addEventListener('error', () => image.remove(), {once: true});
      image.src = `/api/books/${encodeURIComponent(book.id)}/cover`;
      cover.append(image);
    }
    card.addEventListener('click',e=>Ease.pick(e,book));Studio.decorate(card,book);Ease.decorate(card,book);grid.append(card);
  });
  Ease.shelves(filtered,grid,query);
}
function selectFile(file){
  if(!file)return;
  const extension='.'+file.name.split('.').pop().toLowerCase();
  if(!state.config.formats.includes(extension))return toast('This file type is not supported.','error');
  if(file.size>state.config.max_upload_mb*1024*1024) return toast(`Files must be under ${state.config.max_upload_mb} MB.`,'error');
  state.selectedFile=file; $('#upload-selected').hidden=false;$('#selected-name').textContent=file.name;
  $('#selected-size').textContent=fmtBytes(file.size);$('#do-upload').disabled=false;
}
function clearFile(){state.selectedFile=null;$('#file-input').value='';$('#upload-selected').hidden=true;$('#do-upload').disabled=true;}
function uploadSelected() {
  if(!state.selectedFile||state.uploadBusy)return;
  state.uploadBusy=true;$('#do-upload').disabled=true;$('#upload-progress-wrap').hidden=false;
  const form=new FormData();form.append('file',state.selectedFile);
  const xhr=new XMLHttpRequest(); xhr.open('POST','/api/books');xhr.withCredentials=true;
  xhr.upload.onprogress=e=>{ if(e.lengthComputable){ const p=Math.round(e.loaded/e.total*100);$('#upload-stage').textContent=p===100?'Extracting chapters and text…':'Uploading document…';$('#upload-percent').textContent=p===100?'Processing':p+'%';$('#upload-progress').style.width=p+'%';}};
  xhr.onload=async()=>{
    state.uploadBusy=false; $('#do-upload').disabled=false;$('#upload-progress-wrap').hidden=true;
    try{const result=JSON.parse(xhr.responseText);
      if(xhr.status<200||xhr.status>=300)throw new Error(typeof result.detail==='string'?result.detail:'Document upload failed.');
      toast(`“${result.title}” is ready to read!`);clearFile();await loadLibrary();await openBook(result.book_id);
    }catch(e){toast(e.message,'error');}
  };
  xhr.onerror=()=>{state.uploadBusy=false;$('#do-upload').disabled=false;$('#upload-progress-wrap').hidden=true;toast('Upload interrupted. Try again.','error');};
  xhr.send(form);
}
async function loadVoices(){
  if(!state.user)return;
  if(state.config.cloud_ready || state.config.local_tts_ready){
    try{const r=await api('/api/voices');state.voices=r.voices;}
    catch(e){state.voices=[];toast('Narration voices unavailable: '+e.message,'error');}
  }
  renderStudio();
  if(state.book)fillReaderVoices(state.voice);
}
function refreshDeviceVoices(){
  if(!('speechSynthesis' in window))return;
  state.deviceVoices=window.speechSynthesis.getVoices();
  if(state.book)fillReaderVoices(state.voice);
  if(!$('#view-voices').hidden) renderStudio();
}
function deviceVoiceId(v){return 'device:'+v.voiceURI;}
function supportedLanguages(){
  const found=new Set(state.voices.flatMap(v=>v.languages));
  state.deviceVoices.forEach(v=>{if(v.lang)found.add(v.lang.replace('_','-'));});
  found.add('en-US');
  if(state.book){
    let source=state.book.original_language;
    if(![...found].some(v=>v.split('-')[0]===source.split('-')[0]))found.add(source);
  }
  return [...found].sort((a,b)=>langLabel(a).localeCompare(langLabel(b)));
}
function matchingVoices(language){
  const base=language.split('-')[0].toLowerCase();
  return [...state.voices.filter(v=>v.languages.some(l=>l.split('-')[0].toLowerCase()===base)),
    ...state.deviceVoices.filter(v=>v.lang&&v.lang.split(/[-_]/)[0].toLowerCase()===base).map(v=>({name:deviceVoiceId(v),label:v.name,languages:[v.lang],family:'On-device',device:true}))];
}
function fillReaderLanguages(preferred){
  const select=$('#reader-language');select.textContent='';
  const codes=supportedLanguages();
  codes.forEach(l=>select.add(new Option(langLabel(l),l)));
  let next=codes.includes(preferred)?preferred:codes.find(c=>c.split('-')[0]===preferred.split('-')[0])||'en-US';
  select.value=next;state.language=next;
}
function fillReaderVoices(preferred){
  $('#voice-query').value='';$('#voice-hits').hidden=true;
  const select=$('#reader-voice'); const old=preferred||select.value;
  select.textContent='';
  const available=matchingVoices(state.language);
  if((state.config.cloud_ready||state.config.local_tts_ready)&&state.voices.length===0) select.add(new Option('AI voices are loading…',''),undefined);
  for(const voice of available){
    const language=voice.languages.includes(state.language)?state.language:voice.languages.find(l=>l.startsWith(state.language.split('-')[0]))||voice.languages[0];
    const engine=voice.device?'Device':voice.engine==='local'?'Free local AI':'Google Cloud';
    const opt=new Option(`${engine} · ${voice.label||voice.name} (${language})`,voice.name);
    opt.dataset.language=language; select.add(opt);
  }
  if('speechSynthesis' in window && !available.some(v=>v.device)){
    const opt=new Option('Default device voice','device:default');opt.dataset.language=state.language;select.add(opt);
  }
  let selected=available.find(v=>v.name===old)?.name || (old==='device:default'?'device:default':'');
  if(!selected) selected=available.find(v=>v.engine==='local')?.name||available.find(v=>v.device)?.name||available[0]?.name||'';
  select.value=selected||select.options[0]?.value||'';
  state.voice=select.value;updateVoiceInfo();
}
function selectedVoice(){return state.voices.find(v=>v.name===state.voice)||null;}
function selectedVoiceLanguage(){return $('#reader-voice').selectedOptions[0]?.dataset.language||state.language;}
function updateVoiceInfo(){
  const voice=selectedVoice(),device=state.voice.startsWith('device:');
  const local=voice?.engine==='local';
  const note=$('#reader-voice-info');
  if(local)note.textContent='Free Kokoro AI narration runs on the computer hosting VoxLeaf. No cloud speech charge.';
  else if(device)note.textContent='Free device speech. Voice availability and background playback depend on your browser.';
  else if(voice)note.textContent=`${voice.family} · Google Cloud audio may incur usage charges.`;
  else note.textContent='Choose a narration voice to start listening. Install free AI in Settings.';
  $('#reader-pitch-row').hidden=!voice||!voice.supports_pitch_and_speed;
  if(local && state.speed>2){state.speed=2;$('#reader-speed').value=2;updateRanges();}
  $('#reader-translation-note').hidden=!state.book||state.language.split('-')[0]===state.book.original_language.split('-')[0];
  if(!$('#reader-translation-note').hidden)$('#reader-translation-note').textContent=(device||local?
    'Free speech engines do not translate text. Choose the book’s original language, or a Google Cloud narrator with Translation configured.':
    'Google Cloud Translation is used. Automatic translation may contain mistakes and incurs fees.');
}

function renderStudio(){
  if(!state.user)return;
  const select=$('#studio-language'), current=select.value;
  select.textContent='';select.add(new Option('All languages',''));
  for(const code of supportedLanguages())select.add(new Option(langLabel(code),code));
  select.value=[...select.options].some(o=>o.value===current)?current:'';
  const cloud=state.config.cloud_ready, local=state.config.local_tts_ready;
  $('#studio-notice').textContent=local
    ?`Free Kokoro is installed: pick an offline AI voice. ${state.voices.filter(v=>v.engine==='local').length} local voices available.${cloud?' Google Cloud remains optional.':''}`
    :cloud ? 'Google Cloud voices are available (usage-based). To add free offline AI voices, run setup-offline-ai.ps1.'
    : 'Free browser voices are available now. For more natural offline AI narration, run setup-offline-ai.ps1 in your VoxLeaf folder.';
  const chosen=select.value;
  const candidates=[...state.voices.map(v=>({...v,device:false})),
    ...state.deviceVoices.map(v=>({name:deviceVoiceId(v),label:v.name,languages:[v.lang],family:'On-device',device:true}))]
    .filter(v=>!chosen||v.languages.some(l=>l.split('-')[0]===chosen.split('-')[0]));
  const filtered=candidates.filter(v=>voiceMatches(v,$('#studio-query').value));
  const visible=filtered.slice(0,80), grid=$('#voice-grid');grid.textContent='';
  if(!visible.length){grid.innerHTML='<div class="voice-empty">No matching voices. Try another name or language.</div>';return;}
  for(const v of visible){
    const card=document.createElement('div');card.className='voice-card';
    card.innerHTML=`<div class="voice-card-top"><span class="voice-avatar">${icon('mic')}</span><span class="voice-tier">${escapeHtml(v.family)}</span></div><strong>${escapeHtml(v.label||v.name)}</strong><small>${escapeHtml(v.languages.map(langLabel).join(' · '))}</small><button class="btn btn-outline-dark btn-sm">${icon('play')} Hear preview</button>`;
    $('button',card).addEventListener('click',()=>previewStudioVoice(v));grid.append(card);
  }
  if(filtered.length>80){const small=document.createElement('div');small.className='studio-notice';small.textContent=`Showing the first 80 of ${filtered.length} voices. Select a language to narrow the list.`;grid.append(small);}
}
async function previewStudioVoice(v){
  const lang=v.languages[0]||'en-US';
  if(v.device){speakPreview(v.name,lang);return;}
  try{
    const audio=await api('/api/voice-preview',{method:'POST',json:{voice:v.name,language:lang},blob:true});
    playPreviewBlob(audio);
  }catch(e){toast('Voice preview: '+e.message,'error');}
}
function stopPreview(){
  if(state.previewAudio){state.previewAudio.pause();URL.revokeObjectURL(state.previewAudio.src);state.previewAudio=null;}
  if('speechSynthesis' in window && !state.playing && !state.paused) speechSynthesis.cancel();
}
function speakPreview(id,lang){
  if(!('speechSynthesis' in window)) return toast('This browser does not support device speech.','error');
  stopPreview();const u=new SpeechSynthesisUtterance('Every story deserves a voice. Welcome to VoxLeaf.');
  if(id!=='device:default'){const match=state.deviceVoices.find(v=>deviceVoiceId(v)===id);if(match)u.voice=match;}
  u.lang=lang;u.rate=state.speed;
  speechSynthesis.cancel();speechSynthesis.speak(u);
}
function playPreviewBlob(blob){
  stopPreview();const url=URL.createObjectURL(blob), audio=new Audio(url);state.previewAudio=audio;
  audio.onended=()=>{URL.revokeObjectURL(url);if(state.previewAudio===audio)state.previewAudio=null;};
  audio.play().catch(()=>toast('Tap play to allow audio.','error'));
}
async function openBook(id,push=true){
  try{
    if(state.book){await saveProgress();stopPlayback();Ease.release()}
    const response=await api(`/api/books/${encodeURIComponent(id)}`);
    stopPlayback();state.chapterAhead.clear();state.book=response.book;state.chapters=response.chapters;
    state.chapterNumber=Math.min(response.book.progress_chapter,response.book.chapter_count-1);
    state.segmentNumber=response.book.progress_segment;
    state.speed=response.book.speed||1;Ease.opened();state.pitch=response.book.pitch||0;
    state.voice=response.book.narrator||'';
    state.resumeSeconds=Number(response.book.progress_seconds)||0;
    state.revisions[response.book.id]=response.book.progress_revision;state.conflicts.delete(response.book.id);
    state.language=response.book.listening_language||response.book.original_language||'en-US';
    if((state.config.local_tts_ready||state.config.cloud_ready)&&!state.voices.length)await loadVoices();
    if(state.book!==response.book)return;
    setupBookSearch(state.book.id);
    $('#reader-book-title').textContent=state.book.title;
    $('#reader-book-author').textContent=state.book.author||'Your uploaded document';
    $('#player-title').textContent=state.book.title;
    $('#reader-speed').value=state.speed;$('#reader-pitch').value=state.pitch;updateRanges();
    const [bg,fg]=coverScheme(state.book);$('#player-cover').style.background=bg;$('#player-cover').style.color=fg;$('#player-cover').textContent=nameInitial(state.book);
    const chapterSelect=$('#reader-chapter-select');chapterSelect.textContent='';
    for(const ch of state.chapters){
      const label = readerChapterTitle(ch);
      const optionLabel = /^Chapter \d+$/i.test(label) ? label : `${ch.number+1}. ${label}`;
      chapterSelect.add(new Option(optionLabel, String(ch.number)));
    }
    fillReaderLanguages(state.language);fillReaderVoices(state.voice);
    applyReadingTheme();
    await loadChapter(state.chapterNumber,false);
    go('reader',false); $('#player-bar').hidden=false;
    updateResumeBanner(); refreshPreloadStatus();
    Ease.afterOpen();
    if(push) history.pushState({},'',`/reader/${id}`);
  }catch(e){toast(e.message,'error');go('library');}
}
function readerChapterTitle(chapter){
  const fallback = /^Section (\d+)$/i.exec(chapter.title.trim());
  return fallback ? `Chapter ${fallback[1]}` : chapter.title;
}

function setupBookSearch(bookId){
  $('#book-search-panel')?.remove();
  const panel = document.createElement('section');
  panel.id = 'book-search-panel';
  panel.className = 'book-search-panel';
  panel.innerHTML = `<form class="book-search-form">
    <input type="search" aria-label="Find in book" placeholder="Find a word or sentence…" maxlength="1000" required>
    <button class="btn btn-outline-dark btn-sm" type="submit">Find</button>
  </form><p class="book-search-status" role="status"></p>
  <ul class="book-search-results"></ul><nav class="book-search-pages" aria-label="Search result pages" hidden>
    <button class="btn btn-outline-dark btn-sm" type="button">Previous</button>
    <button class="btn btn-outline-dark btn-sm" type="button">Next</button>
  </nav>`;
  $('#reading-chapter-title').before(panel);

  const form = panel.querySelector('form');
  const input = form.querySelector('input');
  const status = panel.querySelector('[role="status"]');
  const list = panel.querySelector('ul');
  const pages = panel.querySelector('nav');
  const [previous, next] = pages.querySelectorAll('button');
  let requestNumber = 0;
  let query = '';
  let offset = 0;
  let nextOffset = null;

  async function search(page){
    const requested = ++requestNumber;
    const isCurrent = () => requested === requestNumber && state.book?.id === bookId && panel.isConnected;
    list.replaceChildren();
    pages.hidden = true;
    status.textContent = 'Searching…';
    try {
      const params = new URLSearchParams({q: query, offset: String(page)});
      const data = await api(`/api/books/${encodeURIComponent(bookId)}/search?${params}`);
      if (!isCurrent()) return;
      offset = page;
      nextOffset = data.next_offset;
      status.textContent = data.results.length
        ? `Matches ${offset + 1}–${offset + data.results.length}`
        : 'No matches found.';
      for (const result of data.results) {
        const item = document.createElement('li');
        const button = document.createElement('button');
        const title = document.createElement('strong');
        const snippet = document.createElement('span');
        const match = document.createElement('mark');
        button.type = 'button';
        title.textContent = readerChapterTitle({title: result.title});
        match.textContent = result.match;
        snippet.append(result.before, match, result.after);
        button.append(title, snippet);
        button.addEventListener('click', async () => {
          if (!isCurrent()) return;
          try {
            stopPlayback();
            if (state.chapterNumber !== result.chapter) await loadChapter(result.chapter);
            if (!isCurrent()) return;
            state.segmentNumber = result.segment;
            updateHighlight(true);
            void saveProgress({seconds: 0});
          } catch (error) {
            if (isCurrent()) status.textContent = error.message;
          }
        });
        item.append(button);
        list.append(item);
      }
      pages.hidden = offset === 0 && nextOffset == null;
      previous.disabled = offset === 0;
      next.disabled = nextOffset == null;
    } catch (error) {
      if (isCurrent()) status.textContent = error.message;
    }
  }

  form.addEventListener('submit', event => {
    event.preventDefault();
    query = input.value.trim();
    if (query) void search(0);
  });
  previous.addEventListener('click', () => { if (offset) void search(Math.max(0, offset - 30)); });
  next.addEventListener('click', () => { if (nextOffset != null) void search(nextOffset); });
}

async function loadChapter(number,resetSegment=true){
  if(!state.book)return;
  const book=state.book;
  const loadId=state.loadId=(state.loadId||0)+1;
  const response=await chapterData(number);
  if(loadId!==state.loadId)return;
  if(state.book!==book)return;
  state.chapter=response;state.chapterNumber=number;
  if(resetSegment)state.segmentNumber=0;
  if(state.segmentNumber>=response.segments.length)state.segmentNumber=0;
  $('#reader-chapter-select').value=String(number);
  $('#reading-chapter-title').textContent=readerChapterTitle(response.chapter);
  $('#player-subtitle').textContent=readerChapterTitle(response.chapter);
  const content=$('#reading-chapter-content');content.textContent='';
  response.paragraphs.forEach((paragraph,pIndex)=>{
    const p=document.createElement('p');p.textContent=paragraph;p.dataset.paragraph=String(pIndex);
    p.setAttribute('title','Click to listen from this passage');
    p.addEventListener('click',e=>{
      if(Ease.word(e,p))return;
      if(!getSelection().isCollapsed)return;
      const first=state.chapter.segments.find(s=>s.paragraph_index===pIndex);
      if(first){stopPlayback();state.segmentNumber=first.number;updateHighlight(true);saveProgress();playCurrent();}
    });
    content.append(p);
  });
  Studio.chapterChanged();Ease.chapter();updateHighlight(false);void renderBookmarks();
}
function updateHighlight(scroll=false){
  if(!state.chapter)return;
  const segment=state.chapter.segments[state.segmentNumber];
  $$('.reading-content p').forEach(p=>p.classList.toggle('active-paragraph',!!segment&&Number(p.dataset.paragraph)===segment.paragraph_index));
  if(scroll&&segment){
    const active=$('.reading-content p.active-paragraph');
    if(active)Ease.center(active);
  }
  $('#player-subtitle').textContent=`${readerChapterTitle(state.chapter.chapter)} · Passage ${Math.min(state.segmentNumber+1,state.chapter.segments.length)}/${state.chapter.segments.length}`;
}
function updateRanges(){ $('#reader-speed-value').textContent=Number(state.speed).toFixed(1)+'×';$('#reader-pitch-value').textContent=String(state.pitch); }
function applyReadingTheme(){
  const paper=$('#reading-paper');paper.classList.remove('light','dark','midnight','sepia','sage','matched');
  if(['light','dark','midnight','sepia','sage','matched'].includes(state.theme))paper.classList.add(state.theme);
  paper.style.setProperty('--reading-font',state.fontSize+'px');
  $('#theme-select').value=state.theme;$('#global-font-size').value=state.fontSize;$('#global-font-label').textContent=state.fontSize+'px';
}
async function saveBookSettings(){
  if(!state.book)return;
  try{await api(`/api/books/${state.book.id}/settings`,{method:'PATCH',json:{narrator:state.voice,listening_language:state.language,speed:state.speed,pitch:state.pitch}});}
  catch(e){toast(e.message,'error');}
}
function setPlayIcon(isPlaying){
  $('#player-play-icon use').setAttribute('href',isPlaying?'#ic-pause':'#ic-play');
  $('#player-play').setAttribute('aria-label',isPlaying?'Pause':'Play');
  $('#playing-bars').classList.toggle('playing',isPlaying);
}
function clearAudioAhead(){
  state.audioAheadVersion++;
  for(const entry of state.audioAhead.values()){
    if(entry.url)URL.revokeObjectURL(entry.url);
    if(entry.promise)entry.promise.then(url=>{if(url)URL.revokeObjectURL(url);}).catch(()=>{});
  }
  state.audioAhead.clear();
}
function audioPositionKey(chapter,segment){
  return `${state.book.id}|${chapter}|${segment}|${state.voice}|${selectedVoiceLanguage()}|${Ease.sourceSpeed()}|${state.pitch}`;
}
function audioRequest(chapter,segment){
  return api(`/api/books/${state.book.id}/audio`,{method:'POST',json:{chapter,segment,voice:state.voice,language:selectedVoiceLanguage(),speed:Ease.sourceSpeed(),pitch:state.pitch},blob:true});
}
function warmAudio(chapter,segment){
  if(!state.book || !state.voice || state.voice.startsWith('device:'))return;
  const key=audioPositionKey(chapter,segment);
  if(state.audioAhead.has(key))return;
  const version=state.audioAheadVersion;
  const entry={url:null,promise:null};
  entry.promise=audioRequest(chapter,segment).then(blob=>{
    if(version!==state.audioAheadVersion || state.audioAhead.get(key)!==entry)return null;
    entry.ticks=blob.ticks;entry.url=URL.createObjectURL(blob);
    return entry.url;
  }).catch(e=>{if(version===state.audioAheadVersion)console.warn('Background prefetch:',e.message);return null;});
  state.audioAhead.set(key,entry);
}
function chapterData(number){
  if(!state.chapterAhead.has(number)){
    const bookId=state.book.id;
    state.chapterAhead.set(number,api(`/api/books/${bookId}/chapters/${number}`).catch(e=>{state.chapterAhead.delete(number);throw e;}));
  }
  // Bound text cache; preserve current and next chapters.
  for(const key of state.chapterAhead.keys())if(key<number-1||key>number+3)state.chapterAhead.delete(key);
  return state.chapterAhead.get(number);
}
async function warmFollowing(){
  if(!state.chapter||!state.book||state.voice.startsWith('device:'))return;
  if(Studio.original())return;
  if(Ease.local())return Ease.buffer();
  const ticket=state.audioAheadVersion, bookId=state.book.id;
  const keep=new Set([audioPositionKey(state.chapterNumber,state.segmentNumber)]);
  let chapter=state.chapterNumber, index=state.segmentNumber, data=state.chapter;
  try{
    for(let step=1;step<=3;step++){
      index++;
      while(index>=data.segments.length){
        chapter++; index=0;
        if(chapter>=state.chapters.length)return;
        data=await chapterData(chapter);
        if(ticket!==state.audioAheadVersion||bookId!==state.book?.id)return;
      }
      keep.add(audioPositionKey(chapter,index));warmAudio(chapter,index);
    }
  }catch(e){console.warn('Chapter prefetch:',e.message);}
  finally{
    if(ticket===state.audioAheadVersion)for(const [key,entry] of state.audioAhead){
      if(!keep.has(key)){if(entry.url)URL.revokeObjectURL(entry.url);state.audioAhead.delete(key);}
    }
  }
}
async function readyAudioUrl(chapter,segment){
  const key=audioPositionKey(chapter,segment), entry=state.audioAhead.get(key);
  if(entry){
    const url=await entry.promise;
    state.audioAhead.delete(key);
    if(url){state.ticks=entry.ticks;return url;}
  }
  const data=await audioRequest(chapter,segment);state.ticks=data.ticks;return URL.createObjectURL(data);
}
function stopPlayback(){
  // Snapshot the old position before resetting the media element or switching chapters.
  if(state.book && state.playbackType && (state.playing||state.paused))void saveProgress();
  state.generation++;state.playing=false;state.paused=false;state.busy=false;
  state.resumeSeconds=0;
  clearAudioAhead();
  if('speechSynthesis' in window)speechSynthesis.cancel();
  const audio=$('#audio-element');audio.pause();audio.removeAttribute('src');audio.load();
  if(state.blobUrl){URL.revokeObjectURL(state.blobUrl);state.blobUrl=null;}
  setPlayIcon(false);$('#player-status').textContent='Ready to play';
  $('#player-seek').disabled=true;$('#player-seek').value=0;
  $('#player-elapsed').textContent='00:00';$('#player-duration').textContent='--:--';
}
function pausePlayback(){
  if(!state.playing)return;
  if(state.playbackType==='device')speechSynthesis.pause();else $('#audio-element').pause();
  state.playing=false;state.paused=true;setPlayIcon(false);$('#player-status').textContent='Paused';saveProgress();
}
function resumePlayback(){
  if(!state.paused)return;
  if(state.playbackType==='device')speechSynthesis.resume();
  else $('#audio-element').play().catch(e=>toast(e.message,'error'));
  state.paused=false;state.playing=true;setPlayIcon(true);$('#player-status').textContent='Playing';
}
function togglePlayback(){
  if(!state.book)return;
  if(state.playing)return pausePlayback();
  if(state.paused)return resumePlayback();
  playCurrent();
}
async function playCurrent(){
  if(!state.book||!state.chapter||state.busy)return;
  let segment=state.chapter.segments[state.segmentNumber];
  if(!segment){await advanceSegment();return;}
  if(Studio.original())return Studio.playOriginal();
  if(!state.voice)return toast('Choose a narration voice.','error');
  if((state.voice.startsWith('device:')||state.voice.startsWith('local:'))&&state.language.split('-')[0]!==state.book.original_language.split('-')[0]){
    return toast('Free speech engines cannot translate books. Choose the original language or enable Google Translation.','error');
  }
  const ticket=++state.generation;
  stopPreview();state.busy=true;state.playing=false;state.paused=false;
  $('#player-status').textContent='Preparing narration…';setPlayIcon(false);updateHighlight(true);
  if(state.voice.startsWith('device:')){
    if(!('speechSynthesis' in window)){state.busy=false;return toast('This browser cannot synthesize speech locally.','error');}
    const voice=state.deviceVoices.find(v=>deviceVoiceId(v)===state.voice);
    const utterance=new SpeechSynthesisUtterance(segment.text);
    if(voice)utterance.voice=voice;
    utterance.lang=selectedVoiceLanguage();utterance.rate=state.speed;utterance.pitch=1+state.pitch/10;utterance.volume=Number($('#reader-volume').value);
    utterance.onstart=()=>{if(ticket!==state.generation)return;state.playing=true;state.busy=false;state.playbackType='device';setPlayIcon(true);$('#player-status').textContent='Device narration';};
    utterance.onend=()=>{if(ticket===state.generation){state.playing=false;state.paused=false;setPlayIcon(false);advanceSegment();}};
    utterance.onerror=e=>{if(ticket===state.generation){state.playing=false;state.busy=false;setPlayIcon(false);toast('Device speech failed: '+e.error,'error');}};
    speechSynthesis.cancel();speechSynthesis.speak(utterance);
    state.busy=false;state.resumeSeconds=0;state.playbackType='device';$('#player-seek').disabled=true;$('#player-duration').textContent='Device';
  }else{
    try{
      const audioUrl=await readyAudioUrl(state.chapterNumber,state.segmentNumber);
      if(ticket!==state.generation){URL.revokeObjectURL(audioUrl);return;}
      if(state.blobUrl)URL.revokeObjectURL(state.blobUrl);
      state.blobUrl=audioUrl;
      const audio=$('#audio-element');audio.src=state.blobUrl;
      Ease.applyTarget(audio,segment,ticket);
      if(state.resumeSeconds>0){
        const resume=state.resumeSeconds;
        const seekToSaved=()=>{if(ticket===state.generation && Number.isFinite(audio.duration)){
          audio.currentTime=Math.min(resume,Math.max(0,audio.duration-0.15));
        }};
        if(audio.readyState>=1)seekToSaved();
        else audio.addEventListener('loadedmetadata',seekToSaved,{once:true});
      }
      state.resumeSeconds=0;
      const googleVoice=selectedVoice();audio.playbackRate=Ease.local()?Ease.rate():googleVoice&&googleVoice.engine!=='local'&&!googleVoice.supports_pitch_and_speed?state.speed:1;
      state.playbackType='audio';state.playing=true;state.busy=false;state.paused=false;
      $('#player-seek').disabled=false;setPlayIcon(true);$('#player-status').textContent=state.voice.startsWith('local:')?'Kokoro · Free local AI':'Google Cloud';
      await audio.play();
      warmFollowing();
    }catch(e){
      if(ticket===state.generation){state.playing=false;state.busy=false;setPlayIcon(false);$('#player-status').textContent='Unable to play';toast(e.message,'error');}
    }
  }
}
async function advanceSegment(){
  if(!state.book)return;
  const bookId=state.book.id;
  const sleeping=Studio.shouldStop();
  state.segmentNumber++;
  if(state.segmentNumber>=state.chapter.segments.length){
    if(state.chapterNumber+1>=state.chapters.length){
      state.segmentNumber=state.chapter.segments.length;
      $('#player-status').textContent='Book finished · Well done!';setPlayIcon(false);toast('You finished this book!');await saveProgress({seconds:0});await loadLibrary();return;
    }
    const nextChapter=state.chapterNumber+1;
    await loadChapter(nextChapter,true);
  }
  void saveProgress({seconds:0});
  if(sleeping){state.busy=false;updateHighlight(true);return}
  if(state.book&&state.book.id===bookId){
    state.busy=false;state.playing=false;state.paused=false;playCurrent();
  }
}
async function jumpSegment(delta){
  if(!state.book)return;
  const pos=state.segmentNumber+delta;
  stopPlayback();
  if(pos<0&&state.chapterNumber>0){await loadChapter(state.chapterNumber-1);if(!state.chapter)return;state.segmentNumber=Math.max(0,state.chapter.segments.length-1);}
  else if(pos>=state.chapter.segments.length&&state.chapterNumber+1<state.chapters.length){await loadChapter(state.chapterNumber+1);state.segmentNumber=0;}
  else state.segmentNumber=Math.max(0,Math.min(pos,state.chapter.segments.length-1));
  updateHighlight(true);await saveProgress({seconds:0});playCurrent();
}
async function saveProgress({seconds}={}){
  if(!state.book)return;
  const audio=$('#audio-element');
  const data={chapter:state.chapterNumber,segment:state.segmentNumber,
    seconds:seconds!==undefined?seconds:(state.resumeSeconds||(state.playbackType==='audio'&&Number.isFinite(audio.currentTime)?audio.currentTime:0))};
  const bookId=state.book.id;
  // Serializing writes prevents older snapshots from overwriting newer ones.
  state.progressQueue=state.progressQueue.catch(()=>{}).then(async()=>{
    data.revision=state.revisions[bookId];
    if(state.conflicts.has(bookId))return;
    try{const result=await api(`/api/books/${bookId}/progress`,{method:'PUT',json:data});state.revisions[bookId]=result.revision;}
    catch(e){state.conflicts.add(bookId);toast('Position could not be saved. Reopen this book before continuing.','error');throw e;}
  }).catch(e=>console.warn('Could not save progress',e.message));
  return state.progressQueue;
}
function updateResumeBanner(){
  const banner=$('#reader-resume-note');
  if(!state.book){banner.hidden=true;return;}
  const segment=state.segmentNumber;
  const elapsed=state.resumeSeconds;
  const hasProgress=state.chapterNumber>0||segment>0||elapsed>1;
  banner.hidden=!hasProgress;
  if(hasProgress)banner.textContent=`Continue from chapter ${state.chapterNumber+1}, passage ${segment+1}${elapsed>0?' at '+fmtTime(elapsed):''}. Press Play to resume.`;
}
function selectedLocalPreload(){
  return !!state.book && !Studio.original() && state.voice.startsWith('local:') && state.config.local_tts_ready;
}
let preloadRevision=0;
async function startBookPreload(chapterOnly=false){
  if(!selectedLocalPreload())return toast('Choose a local Kokoro voice first.','error');
  const book=state.book;
  const json={voice:state.voice,language:selectedVoiceLanguage(),speed:Ease.sourceSpeed()};
  if(chapterOnly)json.chapter=Number($('#reader-chapter-select').value);
  Ease.estimate(json.chapter??0,json.chapter??(state.chapters.length-1)).then(msg=>{if(state.book===book)toast(msg)}).catch(()=>{});
  ++preloadRevision;
  clearTimeout(state.preloadPoll);
  for(const b of $$('.prepare-actions button'))b.disabled=true;
  try{
    const result=await api(`/api/books/${book.id}/preload`,{method:'POST',json});Ease.refresh();
    if(state.book===book)toast(`Preparing ${result.total} ${result.total===1?'passage':'passages'}. You can keep listening.`);
  }catch(e){if(state.book===book)toast(e.message,'error');}
  finally{if(state.book===book)refreshPreloadStatus();}
}
async function cancelBookPreload(){
  if(!state.book)return;
  try{await api(`/api/books/${state.book.id}/preload/cancel`,{method:'POST'});refreshPreloadStatus();}
  catch(e){toast(e.message,'error');}
}
async function refreshPreloadStatus(){
  clearTimeout(state.preloadPoll); state.preloadPoll=null;
  if(!state.book)return;
  const bookId=state.book.id, start=$('#reader-preload-start'), cancel=$('#reader-preload-cancel');
  const revision=++preloadRevision, chapter=$('#reader-preload-chapter');
  start.disabled=chapter.disabled=!selectedLocalPreload();
  start.title=chapter.title=start.disabled?'Choose a local Kokoro voice to enable preparation.':'';
  try{
    const result=await api(`/api/books/${bookId}/preload`);
    if(revision!==preloadRevision || state.book?.id!==bookId)return;
    const job=result.job;
    const active=job&&['queued','running'].includes(job.status);
    start.hidden=chapter.hidden=!!active;cancel.hidden=!active;
    const meter=$('#reader-preload-meter'), label=$('#reader-preload-status');
    meter.hidden=!job;
    if(job){
      meter.max=Math.max(1,job.total);meter.value=Math.min(job.completed,job.total);
      let name=job.voice.split(':')[1]||job.voice;
      const matches=job.voice===state.voice && job.language===selectedVoiceLanguage() && Number(job.speed)===Number(Ease.sourceSpeed());
      const scope=job.end_chapter!=null && job.end_chapter!==job.chapter?'Chapters '+(job.chapter+1)+'–'+(job.end_chapter+1):job.chapter==null?'Entire book':(state.chapters[job.chapter]?readerChapterTitle(state.chapters[job.chapter]):`Chapter ${job.chapter+1}`);
      label.textContent=`${scope} · ${job.status==='complete'?(matches?'Ready':'Cached for another narrator/speed'):job.status==='running'?'Generating audio':job.status==='queued'?'Queued':job.status} · ${Math.floor(100*job.completed/Math.max(1,job.total))}% · ${job.completed}/${job.total} passages · ${name}${job.error?' · '+job.error:''}`;
    }else label.textContent='Press Play to preload upcoming passages automatically.';
    if(!active&&job?.status==='complete')Ease.refresh();
    if(active)state.preloadPoll=setTimeout(refreshPreloadStatus,750);
  }catch(e){$('#reader-preload-status').textContent=e.message;}
}
async function renderBookmarks(){
  const list=$('#reader-bookmark-list');list.textContent='';if(!state.book)return;
  try{
    const book=state.book;
    const result=await api(`/api/books/${book.id}/bookmarks`);
    if(state.book!==book)return;
    if(!result.bookmarks.length){list.innerHTML='<p class="hint">No bookmarks yet. Save a passage you want to revisit.</p>';return;}
    for(const mark of result.bookmarks){
      const item=document.createElement('div');item.className='bookmark-entry';
      const link=document.createElement('button');link.textContent=`Chapter ${mark.chapter+1} · Passage ${mark.segment+1}`+(mark.note?' · '+mark.note:'');
      link.onclick=async()=>{stopPlayback();await loadChapter(mark.chapter);state.segmentNumber=mark.segment;
        if(mark.narrator){state.voice=mark.narrator;state.language=mark.listening_language||state.language;state.speed=mark.speed||1;state.pitch=mark.pitch||0;
          fillReaderLanguages(state.language);fillReaderVoices(state.voice);$('#reader-speed').value=state.speed;$('#reader-pitch').value=state.pitch;updateRanges();await saveBookSettings();}
        state.resumeSeconds=Number(mark.seconds)||0;updateHighlight(true);saveProgress({seconds:state.resumeSeconds});};
      const del=document.createElement('button');del.className='delete-mark';del.innerHTML=icon('x');del.setAttribute('aria-label','Delete bookmark');
      del.onclick=async()=>{await api(`/api/books/${state.book.id}/bookmarks/${mark.id}`,{method:'DELETE'});renderBookmarks();};
      item.append(link,del);list.append(item);
    }
  }catch(e){list.textContent=e.message;}
}
async function addBookmark(label){
  if(!state.book)return;
  const seconds=state.resumeSeconds||(state.playbackType==='audio'?Number($('#audio-element').currentTime)||0:0);
  const note=typeof label==='string'?label:prompt('Optional bookmark label (leave blank for timestamp):','');
  if(note===null)return;
  try{await saveBookSettings();await api(`/api/books/${state.book.id}/bookmarks`,{method:'POST',json:{chapter:state.chapterNumber,segment:state.segmentNumber,seconds,note:note.slice(0,1000)}});toast('Exact playback position bookmarked.');renderBookmarks();}
  catch(e){toast(e.message,'error');}
}
async function deleteBook(){if(state.book)await Ease.trash([state.book.id])}
function renderSettings(){
  if(!state.user)return;
  $('#account-name').textContent=state.user.display_name;
  $('#account-email').textContent=state.user.email||'Guest account';
  $('#account-books').textContent=state.books.length;
  $('#settings-cloud').textContent=state.config.cloud_ready?'Configured':'Not configured';
  $('#settings-ocr').textContent=state.config.ocr_ready?'Configured':'Not configured';
  $('#settings-local-tts').textContent=state.config.local_tts_ready?'Installed · ready':'Not installed';
  $('#settings-local-stt').textContent=state.config.local_stt_ready?'Installed · ready':'Not installed';
  api('/api/me').then(result=>{
    $('#settings-tts-usage').textContent=`${(result.usage.tts||0).toLocaleString()} / ${state.config.max_tts_chars_per_month.toLocaleString()}`;
    $('#settings-translation-usage').textContent=`${(result.usage.translation||0).toLocaleString()} / ${state.config.max_translation_chars_per_month.toLocaleString()}`;
  }).catch(()=>{});
}
async function logout(){
  try{await api('/api/auth/logout',{method:'POST'});}catch{}
  state.user=null;state.books=[];showPublic();
}
async function deleteAccount(){
  if(!confirm('Delete your entire VoxLeaf account, uploaded books, bookmarks and cached audio? This cannot be undone.'))return;
  const response=prompt('Type DELETE to permanently remove all your data:');
  if(response!=='DELETE')return;
  try{await api('/api/account',{method:'DELETE'});Studio.erase();state.user=null;state.books=[];showPublic();toast('Your account and files have been deleted.');}
  catch(e){toast(e.message,'error');}
}
async function previewCurrentVoice(){
  if(!state.voice)return toast('Choose a voice first.','error');
  if(state.voice.startsWith('device:'))return speakPreview(state.voice,selectedVoiceLanguage());
  return previewStudioVoice({...selectedVoice(),languages:[selectedVoiceLanguage()]});
}
function sleepTimer(minutes){
  Studio.nap(minutes*60000);
  if(state.sleepTimeout){clearTimeout(state.sleepTimeout);state.sleepTimeout=null;}
  if(minutes>0){state.sleepTimeout=setTimeout(()=>{pausePlayback();Studio.nap();toast('Your sleep timer has finished.');},minutes*60*1000);toast(`Sleep timer set for ${minutes} minutes.`);}
  else toast('Sleep timer turned off.');
}
async function voiceCommand(wakeMode=false){
  wakeMode=wakeMode===true;
  if(!state.config.local_stt_ready&&!state.config.cloud_ready)return toast('Install Whisper with setup-offline-ai.ps1 to enable free voice commands.','error');
  const engine=state.config.local_stt_ready?'local':'google';
  if(engine==='google'&&!confirm('Local Whisper is not installed. Use Google Cloud Speech-to-Text instead? This may incur charges.'))return;
  if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder)return toast('Voice commands are unavailable in this browser.','error');
  if(state.voiceRecording||!state.book)return;
  const commandBook=state.book;
  const mime=MediaRecorder.isTypeSupported('audio/webm;codecs=opus')?'audio/webm;codecs=opus':MediaRecorder.isTypeSupported('audio/ogg;codecs=opus')?'audio/ogg;codecs=opus':MediaRecorder.isTypeSupported('audio/mp4')?'audio/mp4':'';
  if(!mime)return toast('This browser does not support a compatible microphone recording format.','error');
  let stream;
  try{stream=await navigator.mediaDevices.getUserMedia({audio:true});}
  catch{return toast('Microphone permission is required for voice commands.','error');}
  if(commandBook!==state.book){stream.getTracks().forEach(t=>t.stop());return;}
  if(!wakeMode)pausePlayback();
  state.voiceRecording=true;$('#reader-mic').disabled=true;toast('Listening… Try “Go to chapter twelve”');
  const recorder=new MediaRecorder(stream,{mimeType:mime});const chunks=[];
  recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data);};
  recorder.onstop=async()=>{
    stream.getTracks().forEach(t=>t.stop());state.voiceRecording=false;$('#reader-mic').disabled=false;
    if(wakeMode&&!Studio.isAwake())return;
    const file=new File([new Blob(chunks,{type:mime})],mime.includes('ogg')?'command.ogg':'command.webm',{type:mime});
    const form=new FormData();form.append('file',file);
    try{const result=await api(`/api/speech/recognize?engine=${engine}`,{method:'POST',form});
      if(commandBook!==state.book)return;
      if(wakeMode){
        if(!Studio.isAwake()||!/^hey[ ,]+vox[ -]?leaf[ ,]+/i.test(result.transcript))return;
        result.transcript=result.transcript.replace(/^hey[ ,]+vox[ -]?leaf[ ,]+/i,'');
      }
      if(!result.transcript)return toast('No clear command was recognized.');
      toast('Heard: '+result.transcript);await runVoiceCommand(result.transcript.toLowerCase());
    }catch(e){toast(e.message,'error');}
  };
  recorder.start();setTimeout(()=>{if(recorder.state==='recording')recorder.stop();},5000);
}
async function runVoiceCommand(text){
  if(!state.book)return;
  if(await Studio.command(text))return;
  const target=chapterRequest(text,state.chapters);
  if(target!==null){
    if(target<0||target>=state.chapters.length)return toast(`Chapter not found. Choose 1 to ${state.chapters.length} or say the title.`,'error');
    const book=state.book;
    stopPlayback();await loadChapter(target,true);
    if(state.book!==book)return;
    updateHighlight(true);await saveProgress({seconds:0});
    if(state.book===book&&state.chapterNumber===target)playCurrent();
    return;
  }
  if(/pause|stop reading/.test(text))return pausePlayback();
  if(/resume|start reading|continue|play/.test(text))return togglePlayback();
  if(/next chapter/.test(text)){if(state.chapterNumber+1<state.chapters.length){stopPlayback();await loadChapter(state.chapterNumber+1);playCurrent();}return;}
  if(/previous chapter/.test(text)){stopPlayback();await loadChapter(Math.max(0,state.chapterNumber-1));playCurrent();return;}
  if(/go back|rewind/.test(text)&&/thirty|30/.test(text)){if(state.playbackType==='audio'){$('#audio-element').currentTime=Math.max(0,$('#audio-element').currentTime-30);}else{toast('Device speech cannot seek by seconds; returning to the previous passage.');return jumpSegment(-1);}return;}
  if(/go back|rewind|previous passage/.test(text))return jumpSegment(-1);
  if(/skip|next passage|forward/.test(text))return jumpSegment(1);
  if(/faster|speed up/.test(text)){state.speed=Math.min(2,state.speed+.1);$('#reader-speed').value=state.speed;updateRanges();saveBookSettings();return toast(`Speed ${state.speed.toFixed(1)}×`);}
  if(/slower|slow down/.test(text)){state.speed=Math.max(.5,state.speed-.1);$('#reader-speed').value=state.speed;updateRanges();saveBookSettings();return toast(`Speed ${state.speed.toFixed(1)}×`);}
  toast('Command not recognized. Try “pause”, “next chapter”, or “read faster”.');
}
function designKey(){return $('#dark-mode').checked?'voxleaf_design_dark':'voxleaf_design_light';}
function readDesign(dark){
  let d={};
  try{d=JSON.parse(safeStorage.getItem(designKey()))||{};}catch{}
  const defaults=dark?['#562688','#003c62','#c1a7ff']:['#c7f3c4','#9edafb','#77ba53'];
  ['a','b','c'].forEach((k,i)=>$('#tone-'+k).value=/^#[a-f0-9]{6}$/i.test(d[k])?d[k]:defaults[i]);
  $('#angle').value=d.angle??135;
  paintDesign(d.active===true);
}
function paintDesign(active){
  const d={active,angle:Number($('#angle').value)};
  const el=$('#app-shell');
  for(const k of ['a','b','c']){
    d[k]=$('#tone-'+k).value;
    el.style.setProperty('--tone-'+k,d[k]);
  }
  el.style.setProperty('--direction',d.angle+'deg');
  $('#angle-label').textContent=d.angle+'°';
  $('#use-design').checked=active;
  el.classList.toggle('designed',active);
  safeStorage.setItem(designKey(),JSON.stringify(d));
}
function voiceMatches(v,q){
  const codes=v.languages||[];
  const extra=codes.map(c=>({'en-US':'american usa','en-GB':'british uk'})[c]||'');
  const normalize=x=>x.toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();
  const hay=normalize([v.label,v.name,v.engine,v.family,...codes,...codes.map(langLabel),...extra,/^[ab]f_/i.test(v.name.split(':').pop())?'female':/^[ab]m_/i.test(v.name.split(':').pop())?'male':''].join(' '));
  return normalize(q).split(' ').every(t=>t==='male'?hay.split(' ').includes(t):hay.includes(t));
}
function searchReader(){
  const input=$('#voice-query'),hits=$('#voice-hits'),select=$('#reader-voice');
  hits.replaceChildren();hits.hidden=!input.value.trim();
  if(hits.hidden)return;
  const voices=matchingVoices(state.language);
  for(const opt of select.options){
    const v=voices.find(x=>x.name===opt.value);
    if(!v||!voiceMatches(v,input.value))continue;
    const b=document.createElement('button');b.type='button';b.textContent=opt.text;
    b.onclick=()=>{select.value=opt.value;select.dispatchEvent(new Event('change'));input.value='';hits.hidden=true;select.focus();};
    hits.append(b);
  }
  if(!hits.childElementCount)hits.textContent='No matching voices in this language.';
}
function chapterRequest(raw,chapters){
  const clean=s=>s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();
  const text=clean(raw).replace(/^please /,'').replace(/ please$/,'');
  const match=text.match(/^(?:(?:go(?: back)? to|jump to|skip to|read|play|open|start(?: reading)?(?: at| from)?|take me to) )?(?:the )?chapter (?:number )?(.+)$/);
  if(!match)return null;
  const arg=match[1];
  if(/^\d+$/.test(arg))return Number(arg)-1;
  const small='zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split(' ');
  const tens='x x twenty thirty forty fifty sixty seventy eighty ninety'.split(' ');
  function under100(words){
    if(words.length===1&&small.includes(words[0]))return small.indexOf(words[0]);
    const t=tens.indexOf(words[0]),n=small.indexOf(words[1]);
    if(t>=2&&(words.length===1||(words.length===2&&n>0&&n<10)))return t*10+Math.max(0,n);
    return NaN;
  }
  const words=arg.split(' ');
  let num=under100(words);
  if(words[1]==='hundred'&&small.indexOf(words[0])>0&&small.indexOf(words[0])<10)
    num=small.indexOf(words[0])*100+(words.length===2?0:under100(words.slice(words[2]==='and'?3:2)));
  if(Number.isInteger(num))return num-1;
  const title=arg.replace(/^(called|titled|named) /,'');
  if(!title)return -1;
  const titles=chapters.map(c=>clean(c.title).replace(/^chapter \d+ /,''));
  const exact=titles.indexOf(title);
  if(exact>=0)return titles.lastIndexOf(title)===exact?exact:-1;
  const found=titles.map((v,i)=>v.includes(title)?i:-1).filter(i=>i>=0);
  return found.length===1?found[0]:-1;
}
function setupReadingSpace(){
  const root=document.documentElement, width=$('#reading-width'),bar=$('#player-bar');
  const saved=safeStorage.getItem('voxleaf_full_width');
  if(+saved>=30&&+saved<=100)width.value=saved;
  function resize(){
    $('#width-percent').textContent=width.value+'%';
    root.style.setProperty('--reader-width',width.value+'%');
  }
  resize();
  width.oninput=width.onchange=()=>{
    const paper=$('#reading-paper');
    const top=paper.querySelector('.reading-tools').getBoundingClientRect().bottom;
    const anchor=document.elementFromPoint(innerWidth/2,top+42)?.closest('.reading-content p');
    const offset=anchor?.getBoundingClientRect().top;
    resize();
    if(anchor)paper.scrollTop+=anchor.getBoundingClientRect().top-offset;
    safeStorage.setItem('voxleaf_full_width',width.value);
  };
  let timer,dragging=false;
  function reveal(){
    clearTimeout(timer);
    root.classList.remove('player-idle');
    if(!root.classList.contains('immersed'))return;
    timer=setTimeout(()=>{
      if(!dragging&&!bar.querySelector(':focus-visible'))root.classList.add('player-idle');
    },3000);
  }
  document.addEventListener('fullscreenchange',()=>{dragging=false;reveal();});
  for(const name of ['pointermove','keydown','focusin','wheel']){
    document.addEventListener(name,()=>{if(root.classList.contains('immersed'))reveal();},{passive:true});
  }
  document.addEventListener('pointerdown',e=>{
    if(!root.classList.contains('immersed'))return;
    dragging=bar.contains(e.target);
    reveal();
  });
  for(const name of ['pointerup','pointercancel']){
    document.addEventListener(name,()=>{if(dragging){dragging=false;reveal();}});
  }
}
function setupStudioDock(){
  const panel=$('#listening-studio'), toggle=$('#studio-toggle'), bar=$('#player-bar');
  const narrow=matchMedia('(max-width:950px)');
  function setOpen(value){
    const show=narrow.matches && value;
    panel.classList.toggle('dock-open',show);
    toggle.setAttribute('aria-expanded',String(show));
    if(show)panel.focus({preventScroll:true});
  }
  toggle.onclick=()=>setOpen(!panel.classList.contains('dock-open'));
  narrow.addEventListener('change',()=>setOpen(false));
  document.addEventListener('pointerdown',e=>{
    if(panel.classList.contains('dock-open')&&!panel.contains(e.target)&&!toggle.contains(e.target))setOpen(false);
  });
  document.addEventListener('keydown',e=>{
    if(e.key==='Escape'&&panel.classList.contains('dock-open')&&!document.querySelector('dialog[open]')){
      setOpen(false);toggle.focus({preventScroll:true});
    }
  });
  new ResizeObserver(()=>{
    if(bar.offsetHeight)document.documentElement.style.setProperty('--player-height',bar.offsetHeight+'px');
    else setOpen(false);
  }).observe(bar);
}
function wireExtras(){
  setupStudioDock();
  $('#use-design').onchange=e=>paintDesign(e.target.checked);
  for(const el of $$('#designer input:not([type=checkbox])'))el.oninput=()=>paintDesign(true);
  $('#shuffle-theme').onclick=()=>{
    const hue=Math.random()*360;
    for(const [i,k] of ['a','b','c'].entries()){
      const ctx=document.createElement('canvas').getContext('2d');
      ctx.fillStyle='hsl('+Math.round((hue+[0,55,320][i])%360)+' 74% '+(i===2?62:$('#dark-mode').checked?32:76)+'%)';
      $('#tone-'+k).value=ctx.fillStyle;
    }
    $('#angle').value=Math.floor(Math.random()*360);paintDesign(true);
  };
  $('#studio-query').oninput=renderStudio;
  $('#voice-query').oninput=searchReader;
  $('#voice-query').onkeydown=e=>{if(e.key==='Enter')$('#voice-hits button')?.click();};
  $('#immerse').onclick=async()=>{
    try{await document.documentElement.requestFullscreen();}
    catch{toast('Full screen is unavailable in this window.','error');}
  };
  $('#leave-focus').onclick=()=>document.fullscreenElement?document.exitFullscreen():location.assign('/desktop-focus');
  $('#focus-mic').onclick=()=>$('#reader-mic').click();
  $('#focus-mark').onclick=()=>$('#reader-bookmark').click();
  document.addEventListener('fullscreenchange',()=>{
    const active=!!document.fullscreenElement&&!!state.book;
    document.documentElement.classList.toggle('immersed',active);
    if(state.book)requestAnimationFrame(()=>updateHighlight(true));
  });
  setupReadingSpace();
  document.addEventListener('keydown',e=>{
    if(e.key==='Escape'&&document.documentElement.classList.contains('immersed')&&!document.querySelector('dialog[open]'))$('#leave-focus').click();
  });
}

function wireEvents(){
  wireExtras();
  const nav=target=>go(target);
  $$('[data-nav]').forEach(b=>b.addEventListener('click',()=>nav(b.dataset.nav)));
  $('#app-brand').onclick=e=>{e.preventDefault();nav('library');};
  $('#mobile-menu').onclick=()=>$('#sidebar').classList.toggle('open');
  $('#header-upload').onclick=()=>nav('upload');
  ['#library-add','#banner-add','#empty-add'].forEach(s=>$(s).onclick=()=>nav('upload'));
  $('#library-search').oninput=renderLibrary;
  ['#top-start','#hero-start','#feature-start'].forEach(s=>$(s).onclick=()=>openAuth('signup'));
  $('#top-login').onclick=()=>openAuth('login');
  ['#hero-demo','#hero-art-play'].forEach(s=>$(s).onclick=()=>startGuest());
  $('#auth-close').onclick=()=>$('#auth-dialog').close();
  $('#tab-signup').onclick=()=>setAuthTab('signup');$('#tab-login').onclick=()=>setAuthTab('login');
  $('#auth-submit').onclick=submitAuth;$('#auth-guest').onclick=startGuest;
  $('#auth-google').onclick=()=>location.assign('/api/auth/google/start');
  ['#auth-email','#auth-password','#auth-name'].forEach(s=>$(s).onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();submitAuth();}});
  $('#file-input').onchange=e=>selectFile(e.target.files[0]);
  $('#dropzone').onclick=()=>$('#file-input').click();
  $('#dropzone').onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();$('#file-input').click();}};
  const drop=$('#dropzone');['dragover','dragenter'].forEach(event=>drop.addEventListener(event,e=>{e.preventDefault();drop.classList.add('drag-over');}));
  ['dragleave','drop'].forEach(event=>drop.addEventListener(event,e=>{e.preventDefault();drop.classList.remove('drag-over');}));
  drop.addEventListener('drop',e=>selectFile(e.dataTransfer?.files?.[0]));
  $('#clear-file').onclick=clearFile;$('#do-upload').onclick=uploadSelected;
  $('#studio-language').onchange=renderStudio;
  $('#sidebar-profile').onclick=()=>nav('settings');
  $('#logout-button').onclick=logout;$('#delete-account').onclick=deleteAccount;
  $('#theme-select').onchange=e=>{state.theme=e.target.value;safeStorage.setItem(readerKey(),state.theme);applyReadingTheme();};
  $('#global-font-size').oninput=e=>{state.fontSize=Number(e.target.value);safeStorage.setItem('voxleaf_reader_font',state.fontSize);applyReadingTheme();};
  $('#back-to-library').onclick=async()=>{await saveProgress();await loadLibrary();go('library');};
  $('#reader-chapter-select').onchange=e=>Ease.turn(Number(e.target.value));
  $('#reader-language').onchange=e=>{stopPlayback();state.language=e.target.value;fillReaderVoices('');Ease.refresh();saveBookSettings();refreshPreloadStatus();};
  $('#reader-voice').onchange=e=>Ease.changeVoice(e.target.value);
  $('#reader-speed').oninput=e=>{state.speed=Number(e.target.value);updateRanges();if(Ease.local()||Studio.original()){Ease.speed();return}if(state.playbackType==='audio'&&selectedVoice()?.engine!=='local'&&selectedVoice()&&!selectedVoice().supports_pitch_and_speed)$('#audio-element').playbackRate=state.speed;};
  $('#reader-speed').onchange=()=>{if(!Ease.local()&&!Studio.original())stopPlayback();saveBookSettings();refreshPreloadStatus();};
  $('#reader-pitch').oninput=e=>{state.pitch=Number(e.target.value);updateRanges();};
  $('#reader-pitch').onchange=()=>{stopPlayback();saveBookSettings();};
  $('#reader-font-down').onclick=()=>{state.fontSize=Math.max(15,state.fontSize-1);safeStorage.setItem('voxleaf_reader_font',state.fontSize);applyReadingTheme();};
  $('#reader-font-up').onclick=()=>{state.fontSize=Math.min(28,state.fontSize+1);safeStorage.setItem('voxleaf_reader_font',state.fontSize);applyReadingTheme();};
  $('#reader-theme-cycle').onclick=()=>{const themes=Array.from($('#theme-select').options,o=>o.value);state.theme=themes[(themes.indexOf(state.theme)+1)%themes.length];safeStorage.setItem(readerKey(),state.theme);applyReadingTheme();};
  $('#reader-preload-chapter').onclick=()=>startBookPreload(true);
  $('#reader-preload-start').onclick=()=>startBookPreload(false);$('#reader-preload-cancel').onclick=cancelBookPreload;
  $('#reader-mic').onclick=voiceCommand;$('#reader-sleep').onchange=e=>sleepTimer(Number(e.target.value));$('#reader-volume').oninput=e=>{const v=Number(e.target.value);$('#audio-element').volume=v;$('#reader-volume-label').textContent=Math.round(v*100)+'%';};$('#reader-bookmark').onclick=addBookmark;$('#reader-delete').onclick=deleteBook;$('#preview-voice').onclick=previewCurrentVoice;
  $('#player-play').onclick=togglePlayback;$('#player-stop').onclick=stopPlayback;
  $('#player-next').onclick=()=>jumpSegment(1);$('#player-prev').onclick=()=>jumpSegment(-1);
  const audio=$('#audio-element');
  audio.ontimeupdate=()=>{if(Ease.local())Ease.tick();else if(Number.isFinite(audio.duration)&&audio.duration>0){$('#player-seek').max=String(audio.duration);$('#player-seek').value=String(audio.currentTime);$('#player-elapsed').textContent=fmtTime(audio.currentTime);$('#player-duration').textContent=fmtTime(audio.duration);}
    if(state.playing && Date.now()-state.lastAutoSave>5000){state.lastAutoSave=Date.now();void saveProgress();}};
  audio.onended=()=>{state.playing=false;state.paused=false;setPlayIcon(false);advanceSegment();};
  audio.onpause=()=>{if(state.playing){state.playing=false;state.paused=true;setPlayIcon(false);}};
  audio.onplay=()=>{if(state.playbackType==='audio'){state.playing=true;state.paused=false;setPlayIcon(true);}};
  $('#player-seek').oninput=e=>{if(Ease.local())return Ease.preview(+e.target.value);if(state.playbackType==='audio'&&Number.isFinite(audio.duration)){audio.currentTime=Number(e.target.value);}};
  $('#player-seek').onchange=e=>{if(Ease.local())return Ease.seek(+e.target.value);void saveProgress();};
  document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='hidden'&&state.book)void saveProgress();});
  window.addEventListener('beforeunload',()=>{if(state.book){const data=JSON.stringify({chapter:state.chapterNumber,segment:state.segmentNumber,seconds:state.resumeSeconds||(state.playbackType==='audio'?audio.currentTime||0:0),revision:state.revisions[state.book.id]});
    if(state.conflicts.has(state.book.id))return;
    navigator.sendBeacon?.(`/api/books/${state.book.id}/progress-beacon`,new Blob([data],{type:'application/json'}));}});
  window.onpopstate=()=>{
    if(!state.user){showPublic();return;}
    const route=location.pathname;
    if(route.startsWith('/reader/'))openBook(route.split('/')[2],false);
    else go(['library','upload','voices','settings','discover'].includes(route.slice(1))?route.slice(1):'library',false);
  };
}
document.addEventListener("DOMContentLoaded",()=>initialize().catch(err=>{console.error(err);toast('Failed to initialize VoxLeaf: '+err.message,'error');}));

// Invoked only by the desktop window. Never send an API request for presence.
window.voxleafPresence = (() => {
  const defaultDiscordId = '1588578193512599615'; // Public application ID, kept as a string.
  let owner, prefs, card, privacy, testUntil = 0;
  const persist = () => safeStorage.setItem('discord.v1.' + owner, JSON.stringify(prefs));
  function setup() {
    card = document.createElement('section');
    card.className = 'settings-card';
    card.id = 'discord-settings';
    card.innerHTML = `
      <h2>Discord Rich Presence</h2>
      <p>Share your book title, author, chapter and session time with Discord. Keep Discord desktop open.</p>
      <label class="settings-row">Share activity <input type="checkbox" id="dc-on"></label>
      <button id="dc-test" class="btn btn-outline-dark btn-sm" type="button" disabled>Test Discord for 30 seconds</button>
      <p>Shows a sample activity on Discord without your book details. Open Discord to check your profile.</p>
      <details id="dc-advanced"><summary>Advanced · Discord connection</summary>
        <label class="settings-row">Use Windows launcher for activity <input type="checkbox" id="dc-launcher"></label>
        <p>Try this if Discord shows the launcher instead of your book. Applies to the Windows installer only.</p>
        <label>Application ID override
          <input type="text" inputmode="numeric" maxlength="20" id="dc-id" placeholder="${defaultDiscordId}" autocomplete="off">
        </label>
        <p>Leave blank to use VoxLeaf. Only enter a public numeric application ID.</p>
      </details>
      <label class="settings-row">Include silent reading <input type="checkbox" id="dc-read"></label>
      <label class="settings-row">Receive Android activity over Wi-Fi <input type="checkbox" id="dc-phone"></label>
      <details id="dc-pair"><summary>Pair Android</summary>
        <p>In Android Studio → Discord, enter this PC’s private IPv4 address and the key below. Keep this key private.</p>
        <strong id="dc-address"></strong><code id="dc-key"></code>
        <button type="button" class="btn btn-outline-dark btn-sm" id="dc-new">Replace key</button>
      </details>
      <p id="dc-status" role="status"></p>`;
    $('#view-settings .settings-grid').prepend(card);
    privacy = document.createElement('label');
    privacy.id = 'dc-privacy';
    privacy.innerHTML = '<input type="checkbox"> Hide this book from Discord';
    const indicator = document.createElement('small');
    indicator.id = 'dc-live';
    indicator.hidden = true;
    const enable = document.createElement('button');
    enable.id = 'dc-enable';
    enable.type = 'button';
    enable.className = 'btn btn-outline-dark btn-sm';
    enable.textContent = 'Discord off · Enable sharing';
    enable.hidden = true;
    enable.onclick = () => {
      if (!state.user || owner !== state.user.id || !state.book || prefs.on) return;
      if (!confirm('Share your book title, author, chapter, progress and session time on Discord? This applies to future books too. You can hide individual books or turn sharing off in Settings.')) return;
      $('#dc-on').checked = true;
      $('#dc-read').checked = true;
      card.oninput();
    };
    $('#reader-book-author').after(enable, privacy, indicator);
    $('#dc-test').onclick = () => {
      if (!prefs.on) return;
      testUntil = testUntil > Date.now() ? 0 : Date.now() + 30000;
      $('#dc-test').textContent = testUntil ? 'Stop test' : 'Test Discord for 30 seconds';
    };
    const rotate = () => {
      prefs.key = Array.from(crypto.getRandomValues(new Uint8Array(16)), x=>x.toString(16).padStart(2,'0')).join('');
      $('#dc-key').textContent = prefs.key;
      persist();
    };
    $('#dc-new').onclick = rotate;
    card.oninput = () => {
      prefs.id = $('#dc-id').value.trim();
      prefs.on = $('#dc-on').checked;
      prefs.launcher = $('#dc-launcher').checked;
      $('#dc-test').disabled = !prefs.on;
      if (!prefs.on) testUntil = 0;
      prefs.read = $('#dc-read').checked;
      prefs.phone = $('#dc-phone').checked;
      if (prefs.phone && !prefs.key) rotate();
      $('#dc-pair').hidden = !prefs.phone;
      persist();
    };
    privacy.onchange = () => {
      if (!state.book) return;
      prefs.private[state.book.id] = privacy.firstChild.checked;
      persist();
    };
  }
  return (status, address='') => {
    if (!state.user) {
      owner = null;
      testUntil = 0;
      if (card) card.hidden = privacy.hidden = $('#dc-live').hidden = $('#dc-enable').hidden = true;
      return null;
    }
    if (!card) setup();
    if (owner !== state.user.id) {
      owner = state.user.id;
      testUntil = 0;
      prefs = {on:false, read:true, phone:false, id:'', private:{}};
      try {Object.assign(prefs, JSON.parse(safeStorage.getItem('discord.v1.'+owner)));} catch {}
      card.hidden = false;
      $('#dc-advanced').open = false;
      $('#dc-id').value = prefs.id;
      for (const k of ['on','read','phone','launcher']) $('#dc-'+k).checked = prefs[k];
      $('#dc-pair').hidden = !prefs.phone;
      $('#dc-pair').open = false;
      $('#dc-key').textContent = prefs.key || '';
    }
    $('#dc-address').textContent = address;
    $('#dc-status').textContent = prefs.on ? status : 'Off';
    if ($('#view-settings').hidden || !prefs.on || Date.now() >= testUntil) testUntil = 0;
    $('#dc-test').disabled = !prefs.on;
    $('#dc-test').textContent = testUntil ? 'Stop test (' + Math.ceil((testUntil-Date.now())/1000) + 's)' : 'Test Discord for 30 seconds';
    $('#dc-enable').hidden = !!prefs.on;
    privacy.hidden = !prefs.on;
    privacy.firstChild.checked = !!prefs.private[state.book?.id];
    const live = $('#dc-live');
    live.hidden = !prefs.on;
    if (!prefs.on) return null;
    const reason = privacy.firstChild.checked ? 'Private book' : state.paused ? 'Paused' :
      !state.playing && !prefs.read ? 'Listening only' : status;
    live.textContent = ' · Discord · ' + reason;
    const result = {id:prefs.id || defaultDiscordId, launcher:!!prefs.launcher, key:prefs.phone ? prefs.key : ''};
    if (testUntil) {
      result.book = {title:'VoxLeaf', mode:'reading', chapter:'Discord connection test'};
      return result;
    }
    if (!state.book || !state.chapter || privacy.firstChild.checked || $('#view-reader').hidden ||
        state.paused || (!state.playing && (!prefs.read || document.hidden))) return result;
    const part = state.chapter.segments.length;
    const percent = Math.floor(100*(state.chapterNumber + state.segmentNumber/Math.max(part,1))/Math.max(state.chapters.length,1));
    result.book = {title:state.book.title, author:state.book.author || '',
      mode:state.playing ? 'listening' : 'reading',
      chapter:readerChapterTitle(state.chapter.chapter) + ' · ~' + percent + '%'};
    return result;
  };
})();
