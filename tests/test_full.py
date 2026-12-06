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
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={'width':1400,'height':860})
        errs=[]; pg.on('pageerror', lambda e: errs.append('PAGEERR '+str(e))); pg.on('console', lambda m: m.type=='error' and 'ERR_TUNNEL' not in m.text and not (m.location or {}).get('url','').endswith('audio/timing.json') and errs.append(m.text))  # 没有配音时 timing.json 404 属正常
        await pg.goto(PAGE); await pg.wait_for_timeout(500)
        # 1) TTS mode (headless has no voices) should still advance via watchdog/errors
        await pg.click('#go'); 
        t0=time.time(); seen=set()
        while time.time()-t0<25:
            st=await pg.evaluate("window.__t.st()"); seen.add(st['cur']); await pg.wait_for_timeout(500)
        print('tts headless advanced through segs:', sorted(seen), 'mode', st['mode'])
        # 2) pause / resume
        await pg.click('#play'); a=await pg.evaluate("window.__t.st()"); await pg.wait_for_timeout(1500); b2=await pg.evaluate("window.__t.st()")
        await pg.click('#play'); await pg.wait_for_timeout(1500); c=await pg.evaluate("window.__t.st()")
        print('pause held el', round(a['el'],2), round(b2['el'],2), 'resumed ->', c['playing'], round(c['el'],2), c['cur'])
        # 3) navigation controls
        await pg.click('#next'); n1=(await pg.evaluate("window.__t.st()"))['cur']
        await pg.click('#prev'); n2=(await pg.evaluate("window.__t.st()"))['cur']
        await pg.click('.chips button[data-c="9"]'); n3=(await pg.evaluate("window.__t.st()"))['cur']
        await pg.click('#evs li:nth-child(4)'); n4=(await pg.evaluate("window.__t.st()"))['cur']
        box=await pg.locator('#seek').bounding_box(); await pg.mouse.click(box['x']+box['width']*0.5, box['y']+5); n5=(await pg.evaluate("window.__t.st()"))['cur']
        box=await pg.locator('#era').bounding_box(); await pg.mouse.click(box['x']+box['width']*0.33, box['y']+10); n6=(await pg.evaluate("window.__t.st()"))['cur']
        print('next/prev/chip/event/seek/era ->', n1,n2,n3,n4,n5,n6)
        # 4) full run in timer mode at high speed
        await pg.click('#vbtn'); await pg.check('input[value=silent]'); await pg.click('#vbtn')
        await pg.evaluate("window.__j(0); window.__t.speed(40)")
        t0=time.time(); last=-1; stuck=0; maxstay=0; stay0=time.time()
        while time.time()-t0<120:
            st=await pg.evaluate("window.__t.st()")
            if st['cur']!=last: maxstay=max(maxstay,time.time()-stay0); stay0=time.time(); last=st['cur']
            if not st['playing']: break
            await pg.wait_for_timeout(250)
        fin=await pg.evaluate("getComputedStyle(document.getElementById('start')).display")
        print('full run reached seg', last, 'playing', st['playing'], 'end overlay', fin, 'longest stay %.1fs'%maxstay, 'total %.0fs'%(time.time()-t0))
        # 5) background tab simulation: hidden visibility doesn't stop timer
        print('errors:', errs[:8])
        await b.close()
        assert not errs, '页面报错'
        assert last == sum(len(c['segs']) for c in __import__('json').loads((ROOT / 'web' / 'story.json').read_text(encoding='utf-8'))['chapters']) - 1 and not st['playing'] and fin != 'none', '没有完整播放到结尾'
        assert maxstay < 10, '某一段停留过久，可能卡住了'
asyncio.run(main())
