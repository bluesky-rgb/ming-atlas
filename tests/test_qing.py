"""清朝页面：网站目录里有 audio/timing.json 时应自动切到配音；逐章跳转不应出错。"""
import asyncio, json, shutil
from pathlib import Path
import functools, http.server, threading
ROOT = Path(__file__).resolve().parent.parent
site = ROOT / 'tests' / 'out' / 'qing-site'
if site.exists(): shutil.rmtree(site)
site.mkdir(parents=True)
for f in ('index.html', 'cover.jpg', 'icon.png'):
    shutil.copy(ROOT / 'qing' / f, site / f)
shutil.copytree(ROOT / 'qing' / 'fonts', site / 'fonts')
if (ROOT / 'qing' / 'img' / 'faces').exists():
    shutil.copytree(ROOT / 'qing' / 'img' / 'faces', site / 'img' / 'faces')
if (ROOT / 'qing' / 'img' / 'relief.webp').exists():
    shutil.copy(ROOT / 'qing' / 'img' / 'relief.webp', site / 'img' / 'relief.webp')
(site / 'audio').mkdir()
story = json.loads((ROOT / 'qing' / 'src' / 'story.json').read_text(encoding='utf-8'))
timing = {}
for i in (1, 2, 3):
    t = story['chapters'][0]['segs'][i - 1]['text']
    shutil.copy(ROOT / 'tests' / 'fixtures' / f'c01_s0{i}.mp3', site / 'audio' / f'c01_s0{i}.mp3')
    timing[f'c01_s0{i}'] = {'text': t, 't': [round(k * 1.8 / len(t), 3) for k in range(len(t))] + [2.0]}
(site / 'audio' / 'timing.json').write_text(json.dumps(timing, ensure_ascii=False), encoding='utf-8')
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(type('Q', (http.server.SimpleHTTPRequestHandler,), {'log_message': lambda *a: None}), directory=str(site)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
nseg = sum(len(c['segs']) for c in story['chapters'])
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(args=['--autoplay-policy=no-user-gesture-required'])
        pg = await b.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(f'http://127.0.0.1:{srv.server_address[1]}/index.html'); await pg.wait_for_timeout(800)
        go = await pg.text_content('#go'); print(go)
        await pg.click('#go'); await pg.wait_for_timeout(1000)
        st = await pg.evaluate('window.__t.st()'); print('mode', st['mode'], 'seg', st['cur'])
        await pg.wait_for_timeout(5500)
        st2 = await pg.evaluate('window.__t.st()'); print('after 6.5s seg', st2['cur'], st2['mode'])
        assert '配音版' in go and st['mode'] == 'files' and st2['cur'] >= 2, '应自动使用网站上的配音'
        # 逐章跳到每一章第一段，以及最后一段（尾声回顾），各停留片刻
        firsts, k = [], 0
        for c in story['chapters']:
            firsts.append(k); k += len(c['segs'])
        for i in firsts + [nseg - 1]:
            await pg.evaluate(f'window.__j({i})'); await pg.wait_for_timeout(700)
            assert (await pg.evaluate('window.__t.st()'))['cur'] == i, f'跳转到第 {i} 段失败'
        sub = await pg.text_content('#sub'); assert sub and '页面出错' not in sub, sub
        # 画面跟着旁白走：每段的镜头目标都是有效坐标，特效触发时刻落在段内，镜头不出现非数值
        import math
        nfx = 0
        for i in range(nseg):
            sy = await pg.evaluate(f'window.__t.sync({i})'); nfx += len(sy['fx'])
            for bt in sy['beats']:
                q = bt['q']; assert isinstance(q, list) and len(q) == 2 and all(math.isfinite(v) for v in q + [bt['u']]), (i, bt)
            for f in sy['fx']: assert 0 <= f['u'] <= 1, (i, f)
        cam = (await pg.evaluate('window.__t.st()'))['cam']; assert all(math.isfinite(cam[k]) for k in ('lon', 'lat', 'span')), cam
        print('同步检查：', nfx, '个动作特效')
        assert not errs, errs
        print('qing ok：配音自动加载，', len(firsts), '章逐章跳转无错误'); await b.close()
asyncio.run(main())
