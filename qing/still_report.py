"""统计清朝每段旁白里地图“静止”的时长：两次画面变化之间超过 8 秒算静止。
画面变化按网页里“画面跟着旁白走”的同一套规则计算：地图动作出场、念到地名、年份、长城/运河/河流、
引语、人物、名词第一次出现、战役步骤、动作特效（fx）、句首兜底提示。

    python qing/still_report.py 时间表.json [列出几段]
    python qing/still_report.py 时间表.json --before   # 只算移植前就有的变化（动作、自动地名、步骤）
"""
import json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
story = json.loads((HERE / 'src' / 'story.json').read_text(encoding='utf-8'))
geo = json.loads((HERE / 'src' / 'geo.json').read_text(encoding='utf-8'))
args = [a for a in sys.argv[1:] if not a.startswith('--')]
before = '--before' in sys.argv
T = json.loads(Path(args[0]).read_text(encoding='utf-8'))
TOP = int(args[1]) if len(args) > 1 else 15
P = {**geo['P'], **story['places']}
ALIAS = story.get('alias', {})
names = lambda k: ALIAS.get(k, [k]) if isinstance(k, str) else []
KEYS = sorted([k for k in P if len(k) >= 2], key=len, reverse=True)
RIV = [r['n'].replace(' ', '') for r in geo['RIV']]

people = {g['who'][0] for c in story['chapters'] for g in c['segs'] if g.get('who')}
people |= {w[:-2] for w in people if w.endswith('太后')}
for nh, name, miao, *_ in story.get('emperors', []):
    people |= {nh + '帝', nh + '皇帝', name, '清' + miao} | ({nh} if nh != '天命' else set())
GL = story.get('glossary', {})
seen_terms = set()

rows = []
for ci, c in enumerate(story['chapters'], 1):
    for si, g in enumerate(c['segs'], 1):
        key = f'c{ci:02d}_s{si:02d}'; txt = g['text']; t = T[key]['t']; d = t[-1]; L = len(txt)
        MT = re.sub(r'《[^》]*》', lambda m: '　' * len(m.group()), txt)
        at = lambda i: t[min(i, len(t) - 1)]
        ev = [1.7]
        for a in g['a']:
            if a.get('card') or a.get('recap'): continue
            if 'w' in a: cand, src = [a['w']], txt
            elif 'c' in a: cand, src = [a.get('as', '').split(' · ')[-1]] + names(a['c']), MT
            elif any(k in a for k in ('b', 'x', 'ring')): cand, src = names(a.get('b') or a.get('x') or a.get('ring')), MT
            elif 't' in a: cand, src = [a['t']] + names(a.get('at')), txt
            elif 'vs' in a: cand, src = names(a.get('at')), MT
            elif 'reg' in a: cand, src = [a['reg']], MT
            elif 'r' in a: cand, src = [a.get('lab')] + [w for k in a['r'][1:] for w in names(k)], MT
            else: cand, src = [], MT
            js = [src.find(w) for w in cand if w and src.find(w) >= 0]
            ev.append(at(min(js)) if js else a.get('d', .05) * d)
        # 自动地名（移植前按字数估算出场；移植后按真实读音）——两种都算一次变化
        used = [False] * L
        for k in KEYS:
            for w in names(k):
                j = MT.find(w)
                while j >= 0:
                    if not any(used[j:j + len(w)]):
                        used[j:j + len(w)] = [True] * len(w); ev.append(at(j))
                    j = MT.find(w, j + len(w))
        steps = g.get('steps', [])
        for x in steps:
            j = txt.find(x[1]) if isinstance(x[1], str) else -1
            ev.append(at(j) if j >= 0 else (x[1] if not isinstance(x[1], str) else .5) * d)
        if not before:
            ev += [at(m.start()) for m in re.finditer(r'(1[5-9]\d\d)年(?!代)', txt) if g['y'] - 10 <= int(m.group(1)) <= g.get('y2', g['y']) + 10]
            ev += [at(MT.find(w)) for w in ['长城', '运河'] + RIV if w in MT]
            ev += [at(m.start()) for m in re.finditer(r'“[^”]{4,40}”', txt)]
            ev += [at(MT.find(w)) for w in people if len(w) >= 2 and w in MT]
            for w in GL:
                if w in txt and w not in seen_terms: seen_terms.add(w); ev.append(at(txt.find(w)))
            frm = 0
            for f in g.get('fx', []):
                j = txt.find(f['w'], frm) if f.get('w') else -1
                if j >= 0: frm = j + 1; ev.append(at(j))
                else: ev.append(f.get('d', .1) * d)
            if any(not a.get('auto') and any(k in a for k in ('c', 'b', 'x', 'ring', 'at', 'r')) for a in g['a']):
                pos = 0
                for k, sen in enumerate(re.findall(r'[^。；！？]+[。；！？”]*', txt)):
                    su = at(pos); pos += len(sen)
                    if k and su - max([0] + [x for x in ev if x <= su]) >= 6: ev.append(su)
        if any(a.get('recap') for a in g['a']): ev += [x * d / 20 for x in range(21)]  # 终章回顾全程都在动
        pts = sorted([0] + ev + [d]); gaps = [b - a for a, b in zip(pts, pts[1:])]
        rows.append((key, d, max(gaps), sum(x for x in gaps if x > 8), txt[:28]))

tot = sum(r[1] for r in rows)
print(f'{"移植前" if before else "现在"}：全片 {tot/60:.1f} 分钟；静止超过 8 秒的累计 {sum(r[3] for r in rows)/60:.1f} 分钟；'
      f'最长静止超过 10 秒的段 {sum(r[2] > 10 for r in rows)} 个，超过 15 秒的 {sum(r[2] > 15 for r in rows)} 个')
for r in sorted(rows, key=lambda r: -r[2])[:TOP]:
    print(f'{r[0]}  时长 {r[1]:.0f}s  最长静止 {r[2]:.1f}s  {r[4]}')
