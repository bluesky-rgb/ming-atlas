"""截一段旁白过程中的多帧，检查画面是否随旁白持续变化。用法：python tests/shot_sync.py 段号"""
import asyncio, sys
from pathlib import Path
import functools, http.server, threading
ROOT = Path(__file__).resolve().parent.parent
_srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(type('Q', (http.server.SimpleHTTPRequestHandler,), {'log_message': lambda *a: None}), directory=str(ROOT / 'web')))
threading.Thread(target=_srv.serve_forever, daemon=True).start()
PAGE = f'http://127.0.0.1:{_srv.server_address[1]}/index.html'
OUT = ROOT / 'tests' / 'out'; OUT.mkdir(exist_ok=True)
from playwright.async_api import async_playwright
from PIL import Image
async def main(seg, times):
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page(viewport={'width': 1280, 'height': 760})
        errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(PAGE); await pg.wait_for_timeout(800); await pg.click('#go')
        await pg.evaluate(f'__j({seg})'); t0 = 0; shots = []
        for t in times:
            await pg.wait_for_timeout(int((t - t0) * 1000)); t0 = t
            f = OUT / f'sync_{seg}_{t}.jpg'; el = await pg.query_selector('#mapwrap'); await el.screenshot(path=str(f), quality=80); shots.append(f)
        await b.close(); print('errors', errs)
    ims = [Image.open(f) for f in shots]; w, h = ims[0].size; sw, sh = w // 2, h // 2
    sheet = Image.new('RGB', (sw * 3, sh * ((len(ims) + 2) // 3)), 'white')
    for n, im in enumerate(ims): sheet.paste(im.resize((sw, sh)), ((n % 3) * sw, (n // 3) * sh))
    sheet.save(OUT / f'sync_{seg}.jpg', quality=82)
import json
seg = int(sys.argv[1]) if len(sys.argv) > 1 else 0
st = json.loads((ROOT / 'web' / 'story.json').read_text(encoding='utf-8'))
txt = [g['text'] for c in st['chapters'] for g in c['segs']][seg]
est = max(4.5, len(txt) * .235)  # 和页面在没有配音时的时长估算一致
asyncio.run(main(seg, [round(est * f, 1) for f in (.12, .3, .45, .6, .78, .95)]))
