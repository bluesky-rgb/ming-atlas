"""把 tools/fx/chNN.py 里写的动作特效合并进 web/story.json，并检查：
触发词必须出现在旁白里、地名必须在地图数据里、类型必须是已实现的。
用法：python tools/fx/apply.py 1 2 3 4"""
import importlib.util, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); import geo as G
KINDS = {'move', 'defect', 'attack', 'threat', 'rise', 'death', 'surrender', 'disaster', 'flow', 'capital', 'flood', 'fire', 'cross', 'count', 'diagram', 'quote', 'theme'}
p = ROOT / 'web' / 'story.json'; s = json.loads(p.read_text(encoding='utf-8'))
P = dict(G.P); P.update(s['places'])
def ok_place(x): return x is None or isinstance(x, list) or x in P
errs = []
for n in map(int, sys.argv[1:]):
    spec = importlib.util.spec_from_file_location('m', ROOT / 'tools' / 'fx' / f'ch{n:02d}.py'); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    segs = s['chapters'][n - 1]['segs']
    for si, fx in m.FX.items():
        g = segs[si - 1]; txt = g['text']; pos = 0
        for f in fx:
            if f['k'] not in KINDS: errs.append(f'ch{n} s{si} 未知类型 {f["k"]}')
            j = txt.find(f['w'], pos) if f.get('w') else -1
            if f.get('w') and j < 0: j = txt.find(f['w'])  # 同一个词触发多个效果
            if f.get('w') and j < 0: errs.append(f'ch{n} s{si} 触发词不在旁白里（或顺序不对）：{f["w"]}')
            if j >= 0: pos = j + 1
            for key in ('from', 'to', 'at'):
                if not ok_place(f.get(key)): errs.append(f'ch{n} s{si} 地名不存在：{f.get(key)}')
            for c in f.get('cities', []) + f.get('froms', []):
                if not ok_place(c): errs.append(f'ch{n} s{si} 地名不存在：{c}')
        g['fx'] = fx
    for si, edits in getattr(m, 'EDIT', {}).items():  # 调整已有地图动作：给动作加触发词、删掉重复的标签
        g = segs[si - 1]
        for e in edits:
            if e[0] == 'w':  # ('w', 匹配函数说明, 字段, 值, 触发词)
                _, field, val, w = e
                hit = [a for a in g['a'] if a.get(field) == val]
                if not hit: errs.append(f'ch{n} s{si} 找不到动作 {field}={val}')
                if w not in g['text']: errs.append(f'ch{n} s{si} 动作触发词不在旁白里：{w}')
                for a in hit: a['w'] = w
            elif e[0] == 'drop':
                _, field, val = e; before = len(g['a']); g['a'] = [a for a in g['a'] if a.get(field) != val]
                if len(g['a']) == before: errs.append(f'ch{n} s{si} 要删的动作不存在 {field}={val}')
            elif e[0] == 'cam':
                g['cam'] = e[1]
if errs:
    print('\n'.join(errs)); sys.exit(1)
p.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding='utf-8'); print('已写入', sys.argv[1:])
