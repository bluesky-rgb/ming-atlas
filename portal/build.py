"""生成朝代入口页 portal/index.html，并裁剪入口页用到的字体。

    python portal/build.py

章节目录直接读取各朝代页面：明朝来自 web/story.json，清朝来自 qing/index.html 内嵌的 STORY。
以后新增朝代：把页面放到与 ming/、qing/ 同级的目录，在下面 DYN 里加一项即可。
"""
import json, html
from pathlib import Path
from fontTools.ttLib import TTFont, TTCollection
from fontTools import subset

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'portal'


def qing_story():
    for line in (ROOT / 'qing' / 'index.html').read_text(encoding='utf-8').split('\n'):
        if line.startswith('const STORY = '):
            return json.loads(line[len('const STORY = '):].rstrip(';'))
    raise SystemExit('qing/index.html 里没有找到 STORY')


ming = json.loads((ROOT / 'web' / 'story.json').read_text(encoding='utf-8'))
qing = qing_story()
seg_min = lambda st: round(sum(max(4.5, len(s['text']) * .235) for c in st['chapters'] for s in c['segs']) / 60)

DYN = [
    dict(key='ming', seal='明', name='明朝兴衰图鉴', years='1368 — 1644', span=(1368, 1644), href='ming/',
         ink='#1d1613', accent='#a8281e', gold='#c9a25a',
         lead='从元末群雄、朱元璋起兵，到郑和七下西洋、土木之变、张居正改革，再到甲申国变。北方压力、皇权集中与钱粮三条主线贯穿二百七十六年。',
         chapters=ming['chapters'], minutes=seg_min(ming)),
    dict(key='qing', seal='清', name='清朝兴衰图鉴', years='1644 — 1912', span=(1644, 1912), href='qing/',
         ink='#141a22', accent='#2f5d8a', gold='#d4a73c',
         lead='从后金崛起、山海关入关，到康雍乾盛世、鸦片战争、洋务与戊戌，再到辛亥退位。疆域在地图上一步步扩张，又一块块被割让。',
         chapters=qing['chapters'], minutes=seg_min(qing)),
]

E = html.escape


def card(d):
    chips = ''.join(f'<a class="chip" href="{d["href"]}#c{i + 1:02d}" title="{E(c.get("sub", ""))}"><b>{E(c["num"])}</b>{E(c["title"])}</a>'
                    for i, c in enumerate(d['chapters']))
    return f'''<article class="dyn" style="--ink:{d['ink']};--acc:{d['accent']};--gold:{d['gold']}">
  <a class="shot" href="{d['href']}" aria-label="进入{E(d['name'])}"><img src="{d['href']}cover.jpg" alt="{E(d['name'])}封面：动态地图截图" loading="lazy" width="1200" height="630"></a>
  <div class="body">
    <div class="head"><span class="seal">{d['seal']}</span><div><h2>{E(d['name'])}</h2><p class="meta">{d['years']} · {len(d['chapters'])} 章 · 约 {d['minutes']} 分钟</p></div></div>
    <p class="lead">{E(d['lead'])}</p>
    <a class="go" href="{d['href']}">▶ 从头观看</a>
    <details><summary>章节目录，可直接跳到某一章</summary><nav class="chips">{chips}</nav></details>
  </div>
</article>'''


page = f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>王朝兴衰图鉴</title>
<meta name="description" content="会说话的历史地图：跟着旁白和动态地图，看懂明、清两个王朝的兴衰。">
<meta property="og:type" content="website">
<meta property="og:site_name" content="王朝兴衰图鉴">
<meta property="og:title" content="王朝兴衰图鉴 · 会说话的历史地图">
<meta property="og:description" content="明朝、清朝两部，语音讲解配动态地图，从元末群雄一路讲到宣统退位。">
<meta property="og:url" content="https://bluesky-rgb.github.io/ming-atlas/">
<meta property="og:image" content="https://bluesky-rgb.github.io/ming-atlas/cover.jpg">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta property="og:locale" content="zh_CN">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#16181d">
<link rel="icon" type="image/png" href="icon.png"><link rel="apple-touch-icon" href="icon.png">
<script>/* 旧链接兼容：原来的 …/ming-atlas/#c05 直接转到明朝对应章节 */
if (/^#c\\d{{1,2}}$/.test(location.hash)) location.replace('ming/' + location.hash);</script>
<style>
/* VOICE: 博物馆展厅入口，庄重、克制
   IDEA: 一卷横向展开的历史长卷，两方朱印标出两个王朝
   PICTURE: 1351—1912 的时间长卷，明、清两段色带首尾相接，下方是两张会动的地图封面
   COLOUR and TYPE: 墨色 #16181d、宣纸 #efe6d2、朱红 #a8281e、石青 #2f5d8a、金 #d4a73c；裁剪的思源宋体
   LAYOUT: 标题与长卷占第一屏上半，两张朝代卡并列（窄屏上下排），底部说明 */
@font-face{{font-family:"Atlas Serif";src:url(fonts/atlas-serif-500.woff) format("woff");font-weight:400 500;font-display:swap}}
@font-face{{font-family:"Atlas Serif";src:url(fonts/atlas-serif-900.woff) format("woff");font-weight:600 900;font-display:swap}}
:root{{color-scheme:dark;--bg:#16181d;--bg2:#1e2128;--line:#353a45;--paper:#efe6d2;--dim:#a9aab0;--red:#a8281e;--gold:#d4a73c;--serif:"Atlas Serif","Noto Serif SC","Songti SC","STSong",serif}}
*{{box-sizing:border-box;min-width:0}}
html{{scroll-behavior:smooth}}
body{{margin:0;background:var(--bg);color:var(--paper);font:16px/1.7 var(--serif);overflow-x:clip}}
a{{color:inherit}}
@media (prefers-reduced-motion:reduce){{*,*::before,*::after{{animation:none!important;transition:none!important}}html{{scroll-behavior:auto}}}}
</style>
</head>
<body>
<style>
.hero{{padding:clamp(28px,5vw,64px) max(5vw,18px) 18px;max-width:1240px;margin:0 auto}}
.brand{{display:flex;align-items:center;gap:18px;flex-wrap:wrap}}
.stamps{{display:flex;gap:6px}}
.stamps span{{width:54px;height:54px;display:grid;place-items:center;background:var(--red);color:var(--paper);font-size:32px;font-weight:900;border-radius:4px;box-shadow:inset 0 0 0 3px var(--red),inset 0 0 0 5px rgba(239,230,210,.85)}}
.stamps span+span{{background:#2f5d8a;box-shadow:inset 0 0 0 3px #2f5d8a,inset 0 0 0 5px rgba(239,230,210,.85)}}
h1{{margin:0;font-size:clamp(34px,5vw,52px);font-weight:900;letter-spacing:.14em;line-height:1.05;text-wrap:balance}}
.sub{{margin:14px 0 0;color:var(--dim);font-size:17px;max-width:44em}}
.scroll{{margin:28px 0 6px;position:relative;height:150px;background:linear-gradient(#efe6d2,#e6dbc3);border-radius:4px;box-shadow:0 0 0 1px #c9b994,0 10px 30px rgba(0,0,0,.35);overflow:hidden}}
.scroll::before,.scroll::after{{content:"";position:absolute;top:-6px;bottom:-6px;width:14px;background:linear-gradient(90deg,#5a3a26,#8a5a3a,#5a3a26);border-radius:7px;z-index:2}}
.scroll::before{{left:-4px}}.scroll::after{{right:-4px}}
.scroll svg{{position:absolute;inset:0;width:100%;height:100%}}
.hint{{margin:8px 0 0;color:var(--dim);font-size:14px}}
</style>
<header class="hero">
  <div class="brand"><div class="stamps" aria-hidden="true"><span>明</span><span>清</span></div><h1>王朝兴衰图鉴</h1></div>
  <p class="sub">会说话的历史地图。每一部都是一段语音讲解：镜头随旁白在地图上移动，疆域随年份伸缩，行军、航海、条约与人物在讲到时出现。两部首尾相接，从元末群雄一直讲到宣统退位。</p>
  <div class="scroll" id="scroll" role="img" aria-label="时间长卷：明朝 1368—1644，清朝 1644—1912，两者在 1616—1644 年间并立"><svg id="tl"></svg></div>
  <p class="hint">点长卷上的色带进入对应朝代；推荐先看明朝，再看清朝。</p>
</header>

<style>
.dyns{{max-width:1240px;margin:0 auto;padding:10px max(5vw,18px) 40px;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:26px}}
@media(max-width:820px){{.dyns{{grid-template-columns:minmax(0,1fr)}}}}
.dyn{{background:var(--ink);border:1px solid var(--line);border-radius:6px;overflow:hidden;display:flex;flex-direction:column}}
.shot{{display:block;aspect-ratio:1200/630;overflow:hidden;border-bottom:3px solid var(--acc)}}
.shot img{{width:100%;height:100%;object-fit:cover;display:block;transition:transform .6s}}
.shot:hover img{{transform:scale(1.03)}}
.body{{padding:20px 22px 22px;display:flex;flex-direction:column;gap:14px;flex:1}}
.head{{display:flex;gap:14px;align-items:center}}
.seal{{flex:none;width:52px;height:52px;display:grid;place-items:center;background:var(--acc);color:var(--paper);font-size:30px;font-weight:900;border-radius:4px;box-shadow:inset 0 0 0 3px var(--acc),inset 0 0 0 5px rgba(239,230,210,.85)}}
.dyn h2{{margin:0;font-size:28px;font-weight:900;letter-spacing:.08em;line-height:1.15}}
.meta{{margin:4px 0 0;color:var(--gold);font-size:15px;font-weight:700}}
.lead{{margin:0;color:#ddd3bd;font-size:16px}}
.go{{align-self:flex-start;display:inline-flex;align-items:center;min-height:46px;padding:0 24px;background:var(--acc);color:#fff;text-decoration:none;font-size:17px;font-weight:700;border-radius:4px;border:1px solid rgba(255,255,255,.18)}}
.go:hover{{filter:brightness(1.12)}}
.go:focus-visible,.chip:focus-visible,summary:focus-visible,.shot:focus-visible{{outline:2px solid var(--gold);outline-offset:3px}}
details{{border-top:1px solid var(--line);padding-top:10px}}
summary{{cursor:pointer;color:var(--dim);font-size:14px;min-height:32px;display:flex;align-items:center;gap:6px;list-style:none}}summary::-webkit-details-marker{{display:none}}summary::before{{content:'▸';color:var(--gold);transition:transform .2s}}details[open] summary::before{{transform:rotate(90deg)}}
.chips{{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}}
.chip{{display:inline-flex;gap:6px;align-items:baseline;padding:5px 10px;min-height:34px;border:1px solid var(--line);border-radius:3px;text-decoration:none;font-size:14px;color:#e6dcc6;background:rgba(255,255,255,.03)}}
.chip b{{color:var(--gold);font-weight:700}}
.chip:hover{{border-color:var(--gold)}}
</style>
<main class="dyns">
{''.join(card(d) for d in DYN)}
</main>

<style>
.foot{{max-width:1240px;margin:0 auto;padding:22px max(5vw,18px) 48px;border-top:1px solid var(--line);color:var(--dim);font-size:14px;display:grid;grid-template-columns:minmax(0,1fr) auto;gap:10px 30px}}
.foot p{{margin:0}}
@media(max-width:700px){{.foot{{grid-template-columns:minmax(0,1fr)}}}}
</style>
<footer class="foot">
  <p>海岸线、河湖与行政区界来自 Natural Earth（公有领域）；疆域为依据史书与条约记载的示意性重建，国势曲线为示意。每部页面右下角的“资料”或“参考”中列有史实来源。</p>
  <p><a href="https://github.com/bluesky-rgb/ming-atlas">GitHub 仓库</a></p>
</footer>

<script>
{{
const D = {json.dumps([dict(key=d['key'], name=d['name'], seal=d['seal'], s=d['span'][0], e=d['span'][1], href=d['href'], acc=d['accent']) for d in DYN], ensure_ascii=False)};
const EV = [[1368, '明朝建立'], [1405, '郑和下西洋'], [1449, '土木之变'], [1582, '张居正去世'], [1644, '甲申 · 入关'], [1759, '统一新疆'], [1842, '南京条约'], [1895, '马关条约'], [1912, '宣统退位']];
const svg = document.getElementById('tl'), Y0 = 1340, Y1 = 1925;
function draw() {{
  const W = svg.clientWidth, H = svg.clientHeight; if (!W) return;
  const pad = 26, x = y => pad + (y - Y0) / (Y1 - Y0) * (W - 2 * pad), narrow = W < 560;
  let s = '';
  for (let y = 1350; y <= 1920; y += 50) s += `<line x1="${{x(y)}}" x2="${{x(y)}}" y1="${{H - 30}}" y2="${{H - 24}}" stroke="#7a6a52"/>` + (narrow && y % 100 ? '' : `<text x="${{x(y)}}" y="${{H - 9}}" font-size="12" fill="#6a5a44" text-anchor="middle">${{y}}</text>`);
  s += `<line x1="${{pad}}" x2="${{W - pad}}" y1="${{H - 30}}" y2="${{H - 30}}" stroke="#7a6a52"/>`;
  s += `<rect x="${{x(1616)}}" y="40" width="${{x(1644) - x(1616)}}" height="40" fill="#8a7a5a" opacity=".25"><title>1616—1644 后金/清与明并立</title></rect>`;
  D.forEach((d, i) => {{
    const a = x(d.s), b = x(d.e);
    s += `<a href="${{d.href}}" aria-label="进入${{d.name}}"><g class="band"><rect x="${{a}}" y="44" width="${{b - a}}" height="32" rx="3" fill="${{d.acc}}"/>`
       + `<text x="${{(a + b) / 2}}" y="66" font-size="${{narrow ? 14 : 17}}" font-weight="900" fill="#f4ead6" text-anchor="middle" letter-spacing="2">${{narrow ? d.seal : d.name.replace('兴衰图鉴', '')}} ${{d.s}}—${{d.e}}</text></g></a>`;
  }});
  EV.forEach(([y, t], i) => {{ if (narrow && ![1368, 1644, 1912].includes(y)) return; const X = x(y); s += `<line x1="${{X}}" x2="${{X}}" y1="80" y2="${{H - 30}}" stroke="#a8281e" stroke-dasharray="2 3" opacity=".6"/><circle cx="${{X}}" cy="${{H - 30}}" r="3.5" fill="#a8281e"/>`
    + `<text x="${{X}}" y="${{i % 2 ? 100 : 30}}" font-size="12" fill="#4a3a2a" text-anchor="middle">${{t}}</text>`; }});
  svg.innerHTML = s;
}}
new ResizeObserver(draw).observe(svg);
}}
</script>
</body>
</html>
'''
(OUT / 'index.html').write_text(page, encoding='utf-8')

# 入口页字体：只裁出页面用到的字
chars = {c for c in page if ord(c) > 127} | {chr(i) for i in range(32, 127)} | set('，。、；：？！“”‘’（）《》—…·')
(OUT / 'fonts').mkdir(exist_ok=True)
SRC = Path('/usr/share/fonts/opentype/noto')
for w, name in [(500, 'NotoSerifCJK-Medium.ttc'), (900, 'NotoSerifCJK-Black.ttc')]:
    col = TTCollection(SRC / name)
    idx = next(i for i, f in enumerate(col.fonts) if ' SC' in f['name'].getDebugName(1))
    opts = subset.Options(); opts.flavor = 'woff'; opts.layout_features = ['*']
    font = TTFont(SRC / name, fontNumber=idx, lazy=False)
    sub = subset.Subsetter(opts); sub.populate(text=''.join(chars)); sub.subset(font)
    subset.save_font(font, str(OUT / 'fonts' / f'atlas-serif-{w}.woff'), opts)
print('portal/index.html', len(page), '字符；字体', len(chars), '字')
