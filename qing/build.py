"""把清朝的源文件拼成网页 qing/index.html。

    python qing/build.py            # 生成网页，并检查地名引用和字体缺字
    python qing/build.py --fonts    # 改稿出现新字时：重新裁剪字体后再生成
    python qing/build.py --strict   # 有问题时以非零状态退出（自动测试用）

源文件都在 qing/src/：
  story.json     旁白、章节、地图动作（改稿只改这里）
  geo.json       手工标注的地名坐标、长城、运河、山脉、沙漠等
  map.json       Natural Earth 海岸线、河湖，以及由省界拼出的各时期疆域
  template.html  网页与播放引擎
  voice.json     配音音色与读音替换（“生成配音”流程使用）
"""
import json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / 'src'
story = json.loads((SRC / 'story.json').read_text(encoding='utf-8'))
geo = json.loads((SRC / 'geo.json').read_text(encoding='utf-8'))
mp = json.loads((SRC / 'map.json').read_text(encoding='utf-8'))
problems = []

# 人物画像：tools/fetch_assets.py 在 GitHub 上下载，有头像文件的才登记
pf = HERE.parent / 'data' / 'portraits_qing.json'
if pf.exists():
    # 公有领域只放来源链接；署名许可的另带许可名与作者，网页“参考”里注明（文件名里的繁体字不进网页）
    story['portraits'] = {k: (v['page'] if v.get('pd', True) else [v['page'], v['license'], v.get('artist', ''), v.get('licenseUrl', '')])
                          for k, v in json.loads(pf.read_text(encoding='utf-8')).items()
                          if (HERE / 'img' / 'faces' / f'{k}_face.jpg').exists()}
print('人物画像:', len(story.get('portraits', {})))
# 地形晕渲：tools/relief.py 在 GitHub 上生成；本地没有时网页照常用平面底图
rf = HERE.parent / 'data' / 'relief_qing.json'
if rf.exists() and (HERE / 'img' / 'relief.webp').exists():
    m = json.loads(rf.read_text(encoding='utf-8')); story['relief'] = {k: m[k] for k in ('x0', 'y0', 'x1', 'y1')}
print('地形晕渲:', '有' if 'relief' in story else '无')
# 今日中国国界：tools/modern_border.py 在 GitHub 上生成；没有时网页用今日省界外缘代替
mf = HERE.parent / 'data' / 'modern_china.json'
if mf.exists():
    mp['MODERN'] = json.loads(mf.read_text(encoding='utf-8'))['rings']
print('今日国界:', '有' if 'MODERN' in mp else '无（用省界外缘代替）')
sf = HERE.parent / 'data' / 'scs_china.json'
if sf.exists():
    d = json.loads(sf.read_text(encoding='utf-8')); mp['SCS'] = {'dashes': d['dashes'], 'islands': d['islands']}
print('南海诸岛:', '有' if 'SCS' in mp else '无')

# 地名引用检查：旁白里的地图动作只能用 geo.json 或 story.json 里登记过的地名
places = {**geo['P'], **story['places']}
missing = set()
def chk(k):
    if isinstance(k, str) and k not in places: missing.add(k)
for ch in story['chapters']:
    for s in ch['segs']:
        if not 0 <= s['ev'] < len(ch['events']): problems.append(f'{ch["title"]} 有一段的 ev 超出事件表')
        for st in s.get('steps', []): chk(st[2])
        for a in s['a']:
            for f in ('c', 'b', 'x', 'ring', 'at'):
                chk(a.get(f))
            for k in a.get('r', []): chk(k)
print('地名引用缺失:', '、'.join(sorted(missing)) or '无')
if missing: problems.append('地名引用缺失')
n = sum(len(ch['segs']) for ch in story['chapters']); c = sum(len(s['text']) for ch in story['chapters'] for s in ch['segs'])
print('章', len(story['chapters']), '段', n, '字', c, '约', round(c * 0.235 / 60), '分钟')

def render():
    t = (SRC / 'template.html').read_text(encoding='utf-8')
    for k, v in (('/*STORY*/null', story), ('/*GEO*/null', geo)):
        assert t.count(k) == 1, k
        t = t.replace(k, json.dumps(v, ensure_ascii=False, separators=(',', ':')))
    assert t.count('/*MAP*/') == 1
    return t.replace('/*MAP*/', json.dumps(mp, separators=(',', ':')).replace('</', '<\\/'))

html = render()

import re
def visible_text(h):
    """去掉 CSS/JS 注释后的模板文字（注释里的字不会显示，不必放进字体）。"""
    h = re.sub(r"/\*[\s\S]*?\*/", "", h)
    return re.sub(r"(?<![:'\"\\])//[^\n]*", "", h)
# 需要字体覆盖的字：模板（去掉注释）+ 全部数据
SHOWN = visible_text((SRC / 'template.html').read_text(encoding='utf-8')) + json.dumps(story, ensure_ascii=False) + json.dumps(geo, ensure_ascii=False)

if '--fonts' in sys.argv:  # 按页面用字重新裁剪思源宋体（SIL OFL 1.1）
    from fontTools.ttLib import TTFont, TTCollection
    from fontTools import subset
    noto = Path('/usr/share/fonts/opentype/noto')
    chars = {ch for ch in SHOWN if ord(ch) > 127} | {chr(i) for i in range(32, 127)} | set('，。、；：？！“”‘’（）《》—…·「」【】〔〕')
    (HERE / 'fonts').mkdir(exist_ok=True)
    for w, name in [(500, 'NotoSerifCJK-Medium.ttc'), (700, 'NotoSerifCJK-Bold.ttc'), (900, 'NotoSerifCJK-Black.ttc')]:
        col = TTCollection(noto / name)
        idx = next(i for i, f in enumerate(col.fonts) if ' SC' in f['name'].getDebugName(1))
        opts = subset.Options(); opts.flavor = 'woff'; opts.layout_features = ['*']; opts.notdef_outline = True
        font = TTFont(noto / name, fontNumber=idx, lazy=False)
        sub = subset.Subsetter(opts); sub.populate(text=''.join(chars)); sub.subset(font)
        out = HERE / 'fonts' / f'qing-serif-{w}.woff'
        subset.save_font(font, str(out), opts)
        print(f'{out.name}: {len(chars)} 字, {out.stat().st_size // 1024} KB')

(HERE / 'index.html').write_text(html, encoding='utf-8')
print('qing/index.html', len(html))

try:
    from fontTools.ttLib import TTFont
    cmap = TTFont(HERE / 'fonts' / 'qing-serif-500.woff').getBestCmap()
    miss = sorted({ch for ch in SHOWN if (0x3000 <= ord(ch) <= 0x9FFF or 0xFF00 <= ord(ch) <= 0xFFEF) and ord(ch) not in cmap})
    print('字体缺字:', ''.join(miss) + '  → 运行 python qing/build.py --fonts' if miss else '无')
    if miss: problems.append('字体缺字')
except ImportError:
    pass

if '--strict' in sys.argv and problems:
    sys.exit('构建检查未通过：' + '、'.join(problems))
