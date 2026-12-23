"""Verify the actual APK's WebView entry point and run packaged assets with no network."""
import os, re, sys, zipfile
from pathlib import Path
from playwright.sync_api import sync_playwright

src = Path("src/Studio.java").read_text()
assert "loadDataWithBaseURL" not in src and "web.loadUrl(HOME)" in src
assert 'WebResourceResponse("text/plain", "UTF-8", null)' not in src
home = re.search(r'String HOME = "([^"]+)"', src)[1]
routes = dict(re.findall(r'case "([^"]+)":\s+return asset\("([^"]+)",', src))
assert 'r.isForMainFrame() && HOME.equals(u)' in src
assert 'return asset("index.html", "text/html")' in src
routes[home] = "index.html"
types = {"html":"text/html","js":"application/javascript","css":"text/css","svg":"image/svg+xml"}
assert len(routes) == 4
with zipfile.ZipFile(sys.argv[1]) as apk, sync_playwright() as api:
    dex = apk.read('classes.dex')
    assert home.encode() in dex and b'loadDataWithBaseURL' not in dex
    browser = api.chromium.launch(executable_path=os.getenv("CHROME"), args=["--no-sandbox"])
    page = browser.new_page(viewport={"width":412,"height":892},is_mobile=True,has_touch=True)
    errors, seen = [], set()
    page.on("pageerror",lambda exc:errors.append(str(exc)))
    def serve(route):
        url = route.request.url
        if url not in routes:
            errors.append(url)
            return route.abort()
        seen.add(url)
        name = routes[url]
        route.fulfill(body=apk.read("assets/"+name),content_type=types[name.split(".")[-1]]+"; charset=utf-8")
    page.route("**/*",serve)
    page.add_init_script("""window.Phone={get:()=>'',set:()=>{},books:()=>'[]',models:()=>'[false,false]',voices:()=>'[]',action:cmd=>window.lastCommand=cmd}""")
    page.context.set_offline(True)
    for i in range(2):
        page.goto(home)
        page.get_by_text("Your bookshelf",exact=True).wait_for(timeout=5000)
        assert page.locator("nav button").count()==4
        assert seen==set(routes) and not errors,(errors,seen)
        page.screenshot(path="startup.png")
        page.locator("#add").tap()
        assert page.evaluate("lastCommand")=="import"
        seen.clear()
    browser.close()
    print("PASS: offline APK assets, empty bookshelf, Add book and repeated launch")
