"""截图检查：世系、参考两个标签页，以及点名词弹出的解释卡。"""
import asyncio
from pathlib import Path
import functools, http.server, threading
ROOT = Path(__file__).resolve().parent.parent
_srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(type('Q', (http.server.SimpleHTTPRequestHandler,), {'log_message': lambda *a: None}), directory=str(ROOT / 'web')))
threading.Thread(target=_srv.serve_forever, daemon=True).start()
PAGE = f'http://127.0.0.1:{_srv.server_address[1]}/index.html'
OUT = ROOT / 'tests' / 'out'; OUT.mkdir(exist_ok=True)
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for tag, vp, sc in [('d', {'width': 1440, 'height': 860}, 1), ('m', {'width': 390, 'height': 844}, 2)]:
            pg = await b.new_page(viewport=vp, device_scale_factor=sc)
            errs = []; pg.on('pageerror', lambda e: (errs.append(str(e)), print('ERR', e)))
            await pg.goto(PAGE); await pg.wait_for_timeout(800); await pg.click('#go')
            await pg.evaluate('__j(51)'); await pg.wait_for_timeout(2500)
            await pg.click('#tabs button[data-t=em]'); await pg.wait_for_timeout(300)
            await pg.evaluate("document.querySelector('#emp li.on')?.scrollIntoView({block:'center'})")
            await pg.screenshot(path=str(OUT / f'em_{tag}.jpg'), quality=85)
            await pg.click('#emp li:nth-child(3)'); await pg.wait_for_timeout(800)
            await pg.wait_for_timeout(2500); print(tag, 'after 永乐 click: seg', (await pg.evaluate('__ly(0)'))['cur'], 'year', await pg.evaluate("document.getElementById('year').textContent"))
            await pg.click('#tabs button[data-t=rf]'); await pg.wait_for_timeout(300)
            await pg.screenshot(path=str(OUT / f'rf_{tag}.jpg'), quality=85)
            # 名词：跳到含“一条鞭法”的段，点下划线
            await pg.evaluate('__j(52)'); await pg.wait_for_timeout(5000)
            t = await pg.query_selector('#sub .term')
            if t: await t.dispatch_event('pointerdown', {'bubbles': True}); await pg.wait_for_timeout(300)
            print(tag, 'gloss:', await pg.evaluate("(()=>{const g=document.getElementById('gloss');const r=g.getBoundingClientRect();return [g.className,g.querySelector('b').textContent,r.x,r.y,r.width,r.height,getComputedStyle(g).display]})()"))
            await pg.screenshot(path=str(OUT / f'gl_{tag}.jpg'), quality=85)
            print(tag, 'errors', errs)
        await b.close()
asyncio.run(main())
