"""统计每段旁白中地图“静止”的时长：两次画面变化之间超过 8 秒算静止。
画面变化包括：地图动作出场、念到地名的脉冲、念到年份、河流/长城发亮、引语卡、战役步骤。
用法：python tools/still_report.py 时间表.json"""
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import geo as G
story = json.loads((ROOT / 'web' / 'story.json').read_text(encoding='utf-8'))
T = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
P = dict(G.P); P.update(story['places'])
KEYS = sorted([k for k in P if len(k) >= 2], key=len, reverse=True)
ALIAS = {'北京': ['北平', '北京'], '应天': ['应天', '集庆', '南京']}
names = lambda k: ALIAS.get(k, [k]) if isinstance(k, str) else []
rows = []
for ci, c in enumerate(story['chapters'], 1):
    for si, g in enumerate(c['segs'], 1):
        key = f'c{ci:02d}_s{si:02d}'; txt = g['text']; t = T[key]['t']; d = t[-1]
        at = lambda i: t[min(i, len(t) - 1)]
        ev = [1.7]
        for a in g['a']:
            if a.get('card'): continue
            cand = ([a.get('as')] + names(a.get('c'))) if 'c' in a else names(a.get('b') or a.get('x') or a.get('ring')) if any(k in a for k in ('b', 'x', 'ring')) \
                else ([a['t']] + names(a.get('at'))) if 't' in a else names(a.get('at')) if 'vs' in a else [a['reg']] if 'reg' in a \
                else ([a.get('lab')] + [w for k in a['r'][1:] for w in names(k)]) if 'r' in a else []
            js = [txt.find(w) for w in cand if w and txt.find(w) >= 0]
            ev.append(at(min(js)) if js else a.get('d', .05) * d)
        used = [False] * len(txt)
        for k in KEYS:
            j = txt.find(k)
            while j >= 0:
                if not any(used[j:j + len(k)]):
                    used[j:j + len(k)] = [True] * len(k); ev.append(at(j))
                j = txt.find(k, j + len(k))
        ev += [at(m.start()) for m in re.finditer(r'1[3-6]\d\d年', txt)]
        ev += [at(txt.find(w)) for w in ('黄河', '长江', '运河', '长城') if w in txt]
        ev += [at(m.start()) for m in re.finditer(r'“[^”]{4,40}”', txt)]
        ev += [x[1] * d for x in g.get('steps', [])]
        ev += [at(txt.find(f['w'])) for f in g.get('fx', []) if f.get('w') and f['w'] in txt]  # 动作特效
        people = {w for c2 in story['chapters'] for g2 in c2['segs'] if g2.get('who') for w in [g2['who'][0]]}
        for nh, name, miao, *_ in story.get('emperors', []): people |= {nh + '帝', nh + '皇帝', name, '明' + miao, miao}
        ev += [at(txt.find(w)) for w in people if len(w) >= 2 and w in txt]
        ev += [at(txt.find(w)) for w in story.get('glossary', {}) if w in txt]
        has_focus = any(k in a for a in g['a'] for k in ('c', 'b', 'x', 'ring', 'at', 'r'))
        if has_focus:  # 兜底：句首前 6 秒无变化时补一次
            pos = 0
            for k, sen in enumerate(re.findall(r'[^。；！？]+[。；！？”]*', txt)):
                su = at(pos); pos += len(sen)
                if k and su - max([0] + [x for x in ev if x <= su]) >= 6: ev.append(su)
        pts = sorted([0] + ev + [d]); gaps = [b - a for a, b in zip(pts, pts[1:])]
        rows.append((key, d, max(gaps), sum(x for x in gaps if x > 8), txt[:26]))
tot = sum(r[1] for r in rows)
print(f'全片 {tot/60:.1f} 分钟；静止超过 8 秒的累计 {sum(r[3] for r in rows)/60:.1f} 分钟；最长静止超过 10 秒的段 {sum(r[2] > 10 for r in rows)} 个，超过 15 秒的 {sum(r[2] > 15 for r in rows)} 个')
for r in sorted(rows, key=lambda r: -r[2])[:int(sys.argv[2]) if len(sys.argv) > 2 else 15]:
    print(f'{r[0]}  时长 {r[1]:.0f}s  最长静止 {r[2]:.1f}s  {r[4]}')
