"""截图检查地图：几个典型镜头。用法：python tests/shot_map.py 7 28 45 70 86"""
import asyncio, sys
from pathlib import Path
import functools, http.server, threading
ROOT = Path(__file__).resolve().parent.parent
_srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(type('Q', (http.server.SimpleHTTPRequestHandler,), {'log_message': lambda *a: None}), directory=str(ROOT / 'web')))
threading.Thread(target=_srv.serve_forever, daemon=True).start()
PAGE = f'http://127.0.0.1:{_srv.server_address[1]}/index.html'
OUT = ROOT / 'tests' / 'out'; OUT.mkdir(exist_ok=True)
from playwright.async_api import async_playwright
async def main(segs):
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page(viewport={'width': 1440, 'height': 860})
        errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(PAGE); await pg.wait_for_timeout(800); await pg.click('#go')
        for k in segs:
            await pg.evaluate(f'__j({k})'); await pg.wait_for_timeout(7000)
            el = await pg.query_selector('#mapwrap'); await el.screenshot(path=str(OUT / f'map_{k}.jpg'), quality=82)
        fps = await pg.evaluate("new Promise(r=>{let n=0,t0=performance.now();function f(){n++; if(performance.now()-t0<2000) requestAnimationFrame(f); else r(n/2)} requestAnimationFrame(f)})")
        print('fps', fps, 'errors', errs); await b.close()
asyncio.run(main([int(x) for x in sys.argv[1:]] or [7, 28, 86]))
