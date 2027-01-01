import json,pathlib
from playwright.sync_api import sync_playwright
with sync_playwright() as api:
 browser=api.chromium.launch(executable_path=__import__('os').getenv('CHROME'),args=['--no-sandbox'])
 errors=[]
 for width,height in [(360,780),(800,360),(412,915)]:
  page=browser.new_page(viewport=dict(width=width,height=height))
  page.on('pageerror',lambda e:errors.append(str(e)))
  def serve(route):
   file=route.request.url.split('/')[-1] or 'index.html'
   if (pathlib.Path('assets')/file).exists():route.fulfill(path='assets/'+file)
   else:route.abort()
  page.route('https://voxleaf.invalid/**',serve)
  page.add_init_script('''let data={};window.calls=[];window.Phone={books:()=>JSON.stringify([{id:'00f1',title:'Northwind',author:'N. Field',count:2},{id:'4abc',title:'The Glass Coast',author:'A. Ridge',count:1}]),models:()=>'[true,true]',voices:()=>'[]',get:k=>data[k]||'',set:(k,v)=>data[k]=v,action:(...a)=>calls.push(a)}''')
  page.goto('https://voxleaf.invalid/')
  def fit():assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
  def click(name):page.get_by_text(name,exact=True).first.click(timeout=3500)
  fit();page.screenshot(path='shelf'+str(width)+'.png')
  click('Themes');click('Random theme');click('Light');click('Random theme');click('Dark');fit()
  click('Library');click('Continue reading')
  ch=[{'name':'Chapter '+str(i+1),'parts':['The sea was quiet.','At dawn, the light swept across the bay.'] } for i in range(6)]
  page.evaluate("a=>receive('opened',JSON.stringify(a))",dict(chapters=ch,id='00f1',p=0,m=0))
  fit();page.evaluate("receive('command',' Go to chapter 5.')")
  assert page.locator('#chTitle').inner_text()=='Chapter 5'
  page.locator('#play').click();assert page.evaluate("calls.filter(x=>x[0]!=='state').at(-1)[0]")=='play'
  page.evaluate("receive('state',JSON.stringify({id:'00f1',p:8,m:3456,dur:6000,on:true,status:'Playing'}))")
  page.locator('[aria-label=Bookmark]').click();page.locator('#sheet input').fill('First light');click('Save')
  assert page.evaluate('opts.marks[0].ms')==3456
  page.locator('[aria-label=Fullscreen]').click();fit();assert page.locator('.tools').is_hidden()
  page.locator('[aria-label=Fullscreen]').click()
  page.locator('[aria-label=Search]').click();page.locator('#sheet input').fill('quiet. At dawn')
  assert page.locator('#sheet .list').count()==6;page.locator('#sheet .list').first.click()
  click('Bookmarks');page.locator('#sheet .list').click();assert page.evaluate('ms')==3456
  page.locator('[aria-label=Studio]').click();click('Prepare chapter');assert page.evaluate("calls.filter(x=>x[0]!=='state').at(-1)[0]")=='prepare'
  page.evaluate("settings()")
  page.get_by_placeholder("PC address",exact=False).fill("192.168.1.8")
  page.get_by_placeholder("32-character pairing key").fill("a"*32)
  click("Share via PC")
  assert page.evaluate("get('dcOn',false)")
  click("Hide this book from Discord")
  assert page.evaluate("get('dcHide00f1',false)")
  click("Stop sharing to PC")
  assert not page.evaluate("get('dcOn',true)")
  page.evaluate('back();back()');click('Discover');fit()
  print('passed',width,height,flush=True);page.close()
 assert not errors,errors
