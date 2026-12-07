import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import geo as G
import numpy as np
def cat(pts, n=6):
    P=[pts[0]]+pts+[pts[-1]]; out=[]
    for i in range(1,len(P)-2):
        p0,p1,p2,p3=[np.array(v,float) for v in (P[i-1],P[i],P[i+1],P[i+2])]
        for k in range(n):
            u=k/n; out.append(.5*((2*p1)+(-p0+p2)*u+(2*p0-5*p1+4*p2-p3)*u*u+(-p0+3*p1-3*p2+p3)*u**3))
    out.append(np.array(pts[-1],float)); return [list(map(float,p)) for p in out]
r=lambda L:[[round(a,2),round(b,2)] for a,b in L]
JIAOZHI=[(108.0,21.5),(107.2,21.0),(106.6,20.6),(105.9,19.6),(105.8,18.9),(106.5,17.6),(107.2,16.8),(106.2,16.9),(105.0,18.3),(104.0,19.4),(103.4,20.6),(102.4,21.6),(103.4,22.6),(104.4,22.8),(105.8,22.9),(106.7,22.0)]
# 陆地轮廓：优先用 Natural Earth 真实海岸线（data/ne_land.json，由 GitHub 上的“下载外部素材”流程生成），没有时退回手绘
_ne = HERE.parent / 'data' / 'ne_land.json'
LANDS = json.loads(_ne.read_text())['rings'] if _ne.exists() else [r(G.ASIA)] + [r(v) for v in G.ISLANDS.values()]
geo={'P':{k:list(v) for k,v in G.P.items()},'LANDS':LANDS,'MING':r(G.MING),'JIAOZHI':r(JIAOZHI),
 'JURCHEN':r(G.JURCHEN),'LIAO_LOST':r(G.LIAO_LOST),'HUANGHE':r(cat(G.HUANGHE)),'CHANGJIANG':r(cat(G.CHANGJIANG)),'MING_BORDER':r(G.MING_BORDER),
 'WALL':r(G.GREAT_WALL+G.LIAO_WALL[1:]),'CANAL':r(G.CANAL),'COAST':r(G.CHINA_COAST),'MN':[[111.3,40.1],[112.5,40.65],[113.8,41.15],[115.0,41.35],[116.3,41.05],[117.6,40.75],[118.9,40.5],[119.6,40.3],[120.7,41.25],[121.1,41.65],[122.0,42.25],[123.0,42.65],[124.0,42.85],[123.0,44.0],[121.0,45.5],[117.0,46.2],[113.0,45.3],[110.0,43.5],[109.5,41.5]]}
story=json.load(open(HERE / 'story.json', encoding='utf-8'))
places=dict(geo['P']); places.update(story['places'])
missing=set()
def chk(k):
    if isinstance(k,str) and k not in places: missing.add(k)
for ch in story['chapters']:
    for s in ch['segs']:
        for st in s.get('steps',[]): chk(st[2])
        for a in s['a']:
            for f in ('c','b','x','ring'):
                if f in a and isinstance(a[f],str): chk(a[f])
            if 'at' in a: chk(a['at'])
            if 'r' in a: [chk(k) for k in a['r']]
print('地名引用缺失:', missing or '无')
problems = ['地名引用缺失'] if missing else []
n=sum(len(ch['segs']) for ch in story['chapters']); c=sum(len(s['text']) for ch in story['chapters'] for s in ch['segs'])
print('segs',n,'chars',c,'est min',round(c*0.235/60,1))
_pj = HERE.parent / 'data' / 'portraits.json'
if _pj.exists():  # 有头像的皇帝（年号 → 来源页），由“下载外部素材”流程生成
    story['portraits'] = {k: v['page'] for k, v in json.loads(_pj.read_text(encoding='utf-8')).items() if (HERE / 'img' / 'emperors' / f'{k}_face.jpg').exists()}
# 今日中国国界、南海诸岛、地形晕渲（与清朝页面共用 data/ 里的素材；没有就不画）
for _k, _f in (('MODERN', 'modern_china.json'), ('SCS', 'scs_china.json')):
    _p = HERE.parent / 'data' / _f
    if _p.exists():
        _d = json.loads(_p.read_text(encoding='utf-8'))
        geo[_k] = _d['rings'] if _k == 'MODERN' else {'dashes': _d['dashes'], 'islands': _d['islands']}
_pol = json.loads((HERE / 'polities.json').read_text(encoding='utf-8')); geo['POL'] = _pol['pol']; geo['ZHU'] = _pol['zhu']  # 各方势力示意疆域（web/make_polities.py 生成）
_rm = HERE.parent / 'data' / 'relief_ming.json'
if _rm.exists() and (HERE / 'img' / 'relief.webp').exists():
    story['relief'] = dict(json.loads(_rm.read_text(encoding='utf-8')), src='img/relief.webp')
html=open(HERE / 'template.html', encoding='utf-8').read().replace('/*GEO*/null',json.dumps(geo,ensure_ascii=False,separators=(',',':'))).replace('/*STORY*/null',json.dumps(story,ensure_ascii=False,separators=(',',':')))
open(HERE / 'index.html', 'w', encoding='utf-8').write(html); print(len(html))

# 检查裁剪字体是否覆盖了页面上所有的字（注释里的字不算）
import re as _re
def visible_text(h):
    """去掉 CSS/JS 注释后的页面文字（注释里的字不会显示，不必放进字体）。"""
    h = _re.sub(r"(?<![\w\"'])/\*[\s\S]*?\*/", "", h)  # 不把 accept="audio/*" 这类属性当成注释开头
    return _re.sub(r"(?<![:'\"\\])//[^\n]*", "", h)
try:
    sys.path.insert(0, str(HERE)); import brotli_shim  # noqa: F401  读 woff2 需要 brotli
    from fontTools.ttLib import TTFont
    cmap = TTFont(HERE / 'fonts' / 'ming-serif-500.woff2').getBestCmap()
    miss = sorted({c for c in visible_text(html) if (0x3000 <= ord(c) <= 0x9FFF or 0xFF00 <= ord(c) <= 0xFFEF) and ord(c) not in cmap})
    print('字体缺字:', ''.join(miss) + '  → 运行 python web/make_fonts.py' if miss else '无')
    if miss: problems.append('字体缺字')
except ImportError:
    pass

# 用 node 检查页面脚本有没有语法错误（装了 node 才检查）
import shutil as _sh, subprocess as _sp, tempfile as _tf, re as _re2
if _sh.which('node'):
    _js = _re2.findall(r'<script>([\s\S]*?)</script>', html)[-1]
    with _tf.NamedTemporaryFile('w', suffix='.js', delete=False, encoding='utf-8') as _f: _f.write(_js)
    _r = _sp.run(['node', '--check', _f.name], capture_output=True, text=True)
    print('脚本语法:', '正常' if _r.returncode == 0 else _r.stderr.strip().splitlines()[-1])
    if _r.returncode: problems.append('脚本语法错误')

# --strict：有问题时以非零状态退出（自动测试用）
if '--strict' in sys.argv and problems:
    sys.exit('构建检查未通过：' + '、'.join(problems))
