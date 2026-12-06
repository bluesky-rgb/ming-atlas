from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
import functools, http.server, threading
_srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(type('Q', (http.server.SimpleHTTPRequestHandler,), {'log_message': lambda *a: None}), directory=str(ROOT / 'web')))
threading.Thread(target=_srv.serve_forever, daemon=True).start()
PAGE = f'http://127.0.0.1:{_srv.server_address[1]}/index.html'  # 用本地服务器打开，字体等资源才能正常加载
FIX = ROOT / 'tests' / 'fixtures'
OUTDIR = ROOT / 'tests' / 'out'; OUTDIR.mkdir(exist_ok=True)
import asyncio, time
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(args=['--autoplay-policy=no-user-gesture-required'])
        pg = await b.new_page()
        errs=[]; pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(PAGE); await pg.wait_for_timeout(400)
        await pg.click('#vbtn')
        await pg.set_input_files('#files', [str(FIX / f'c01_s0{i}.mp3') for i in (1,2,3)])
        print(await pg.text_content('#fstat'))
        await pg.click('#vbtn'); await pg.click('#go')
        t0=time.time(); log=[]
        while time.time()-t0<14:
            st=await pg.evaluate("window.__t.st()"); log.append((round(time.time()-t0,1),st['cur'],st['mode'])); await pg.wait_for_timeout(700)
        print(log); print('errors', errs); await b.close()
asyncio.run(main())
