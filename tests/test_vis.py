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
SEGS=[7,9,17,19,28,38,43,47,57]
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page(viewport={'width':1400,'height':860})
        await pg.goto(PAGE); await pg.wait_for_timeout(400)
        await pg.click('#vbtn'); await pg.check('input[value=silent]'); await pg.click('#vbtn'); await pg.click('#go')
        for i,sg in enumerate(SEGS):
            await pg.evaluate(f"window.__j({sg}); window.__t.speed(2.2)"); await pg.wait_for_timeout(5200)
            await pg.screenshot(path=str(OUTDIR / f'vis_{i}.png'))
        await b.close()
asyncio.run(main())
