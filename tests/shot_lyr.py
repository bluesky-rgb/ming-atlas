from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
import functools, http.server, threading
_srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(type('Q', (http.server.SimpleHTTPRequestHandler,), {'log_message': lambda *a: None}), directory=str(ROOT / 'web')))
threading.Thread(target=_srv.serve_forever, daemon=True).start()
PAGE = f'http://127.0.0.1:{_srv.server_address[1]}/index.html'  # 用本地服务器打开，字体等资源才能正常加载
FIX = ROOT / 'tests' / 'fixtures'
OUTDIR = ROOT / 'tests' / 'out'; OUTDIR.mkdir(exist_ok=True)
import asyncio
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for name,vp in [('d',{'width':1440,'height':860}),('m',{'width':390,'height':844})]:
            pg = await b.new_page(viewport=vp, device_scale_factor=1 if name=='d' else 2)
            errs=[]; pg.on('pageerror', lambda e: errs.append(str(e)))
            await pg.goto(PAGE); await pg.wait_for_timeout(800)
            await pg.click('#go'); await pg.click('#lbtn')
            await pg.evaluate('__j(52)'); await pg.wait_for_timeout(9500)
            await pg.screenshot(path=str(OUTDIR / f'lyr_{name}.jpg'), quality=85); print(await pg.evaluate("document.querySelector('#lsc p.on').innerHTML"))
            # click a line from another segment
            await pg.evaluate("document.querySelectorAll('#lsc p')[30].click()"); await pg.wait_for_timeout(1500)
            info = await pg.evaluate("({cur: window.__t ? null:null, on: document.querySelector('#lsc p.on')?.dataset.k, sub: getComputedStyle(document.getElementById('sub')).display})")
            print(name, info, errs)
        await b.close()
asyncio.run(main())
