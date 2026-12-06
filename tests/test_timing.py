from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
import functools, http.server, threading
_srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(type('Q', (http.server.SimpleHTTPRequestHandler,), {'log_message': lambda *a: None}), directory=str(ROOT / 'web')))
threading.Thread(target=_srv.serve_forever, daemon=True).start()
PAGE = f'http://127.0.0.1:{_srv.server_address[1]}/index.html'  # 用本地服务器打开，字体等资源才能正常加载
FIX = ROOT / 'tests' / 'fixtures'
OUTDIR = ROOT / 'tests' / 'out'; OUTDIR.mkdir(exist_ok=True)
import asyncio, json, time
from playwright.async_api import async_playwright
story = json.loads((ROOT / 'web' / 'story.json').read_text(encoding='utf-8'))
t1 = story['chapters'][0]['segs'][0]['text']
# 第 1 段：所有字在前 0.6 秒内读完；第 2 段：原稿对不上（模拟改稿后旧时间表）
timing = {'c01_s01': {'text': t1, 't': [round(i * 0.6 / len(t1), 3) for i in range(len(t1))] + [0.6]},
          'c01_s02': {'text': '旧稿', 't': [0, 0.1, 0.2]}}
tj = OUTDIR / 'timing.json'; tj.write_text(json.dumps(timing, ensure_ascii=False), encoding='utf-8')
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(args=['--autoplay-policy=no-user-gesture-required'])
        pg = await b.new_page(viewport={'width': 1440, 'height': 860})
        errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(PAGE); await pg.wait_for_timeout(400)
        await pg.click('#vbtn')
        await pg.set_input_files('#files', [str(FIX / f'c01_s0{i}.mp3') for i in (1, 2, 3)] + [str(tj)])
        await pg.wait_for_timeout(300)
        stat = await pg.text_content('#fstat'); toast = await pg.text_content('#toast')
        print(stat, '|', toast)
        await pg.click('#vbtn'); await pg.click('#go')
        await pg.wait_for_timeout(1100)
        rd = await pg.evaluate("[...document.querySelectorAll('#sub .r')].map(e=>e.textContent).join('').length")
        st = await pg.evaluate('window.__t.st()')
        print('seg', st['cur'], 'mode', st['mode'], 'read', rd, '/', len(t1))
        assert '1 段有逐字时间' in stat and '1 段旁白已改稿' in toast
        assert st['cur'] == 0 and st['mode'] == 'files' and rd == len(t1), '时间表应让整句在 0.6 秒内高亮完'
        print('timing ok; errors', errs); assert not errs
        await b.close()
asyncio.run(main())
