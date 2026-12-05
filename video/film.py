import sys, os, math, subprocess
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np, cv2
from PIL import Image, ImageDraw
import make as M
from make import (tsprite, blit, reveal, ovl, ss_sprite, seal, ez, ezio, clamp, mix, catmull, font,
                  SERIF_B, SERIF, SERIF_R, SANS, SANS_R, PAPER, INK, RED, GOLD, DIM, LIGHT, CAPC, W, H, FPS)
import geo as G

from pathlib import Path as _P
_HERE = _P(__file__).resolve().parent
OUT = str(_HERE / 'out' / 'v2')
os.makedirs(OUT, exist_ok=True)
KX = math.cos(math.radians(32))
TOTAL = 110.5

ENEMY = (58, 82, 104)
REBEL = (204, 108, 44)
SILVER = (238, 238, 242)

# ---------------- layers ----------------
PB = M.PAPERBG.astype(np.float32)
def tint(img, k): return np.clip(img * np.array(k, np.float32), 0, 255).astype(np.uint8)
SEA = tint(PB, (.86, .90, .92)); LAND = tint(PB, (.99, .99, .99)); MINGL = tint(PB, (1.0, .91, .78)); JURL = tint(PB, (.72, .78, .84))
SEA_D = tint(PB, (.10, .11, .13)); LAND_D = tint(PB, (.17, .16, .16)); MING_D = tint(PB, (.27, .20, .16)); JUR_D = tint(PB, (.15, .17, .20))


def lay(a, b, d): return a if d <= .002 else cv2.addWeighted(b, d, a, 1 - d, 0)


# ---------------- camera ----------------
KF = [(0, 111.5, 33.0, 36), (6.0, 111.5, 33.0, 37), (8.2, 118.2, 32.45, 235), (13.4, 118.3, 32.45, 245),
      (16.4, 113.0, 33.5, 40), (18.0, 113.0, 33.5, 41), (19.8, 117.5, 36.0, 92), (25.4, 117.5, 35.9, 96),
      (26.4, 117.8, 35.2, 88), (29.6, 117.8, 35.2, 90), (31.0, 120.2, 30.6, 120), (31.6, 120.2, 30.6, 120), (34.6, 82.0, 13.5, 21),
      (45.4, 82.0, 13.5, 21.6), (48.2, 115.0, 40.5, 225), (57.8, 115.0, 40.45, 238), (60.4, 120.0, 27.5, 37), (69.8, 120.0, 27.5, 38.5),
      (72.2, 123.9, 41.75, 250), (78.2, 123.9, 41.75, 262), (79.8, 121.6, 40.9, 118), (80.8, 121.6, 40.9, 120), (82.6, 110.5, 36.0, 92),
      (85.8, 110.5, 36.0, 95), (88.2, 113.6, 37.6, 104), (99.8, 114.0, 37.8, 110), (102.8, 107.0, 33.4, 37), (TOTAL, 107.0, 33.4, 38.5)]


def cam(t):
    for i in range(len(KF) - 1):
        a, b = KF[i], KF[i + 1]
        if t <= b[0]:
            u = ezio((t - a[0]) / max(1e-6, b[0] - a[0]))
            return (a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u, math.exp(math.log(a[3]) + (math.log(b[3]) - math.log(a[3])) * u))
    return KF[-1][1:]


def proj(pts, c):
    p = np.asarray(pts, np.float64)
    return np.stack([(p[:, 0] - c[0]) * KX * c[2] + W / 2, (c[1] - p[:, 1]) * c[2] + H / 2], 1)


def P1(lonlat, c): return proj([lonlat], c)[0]
def i16(s): return np.round(s * 16).astype(np.int32)


ASIA_A = np.array(G.ASIA); ISL = [np.array(v) for v in G.ISLANDS.values()]
LANDS = [ASIA_A] + ISL
MING_A = np.array(G.MING); LIAO_A = np.array(G.LIAO_LOST); JUR_A = np.array(G.JURCHEN)


def resample(pts, step):
    pts = np.asarray(pts, float); out = [pts[0]]
    for a, b in zip(pts[:-1], pts[1:]):
        d = math.hypot((b[0] - a[0]) * KX, b[1] - a[1]); n = max(1, int(d / step))
        for k in range(1, n + 1): out.append(a + (b - a) * k / n)
    return np.array(out)


BORDER_R = resample(G.MING_BORDER, .04)
WALL_R = resample(G.GREAT_WALL + G.LIAO_WALL[1:], .04)
HH_R = resample(catmull(G.HUANGHE, 8), .05); CJ_R = resample(catmull(G.CHANGJIANG, 8), .05); CANAL_R = resample(G.CANAL, .03)


def dashes(fr, s, col, th, dash=14, gap=10):
    seg = np.hypot(*np.diff(s, axis=0).T); cum = np.concatenate([[0], np.cumsum(seg)])
    on = ((cum[:-1] + cum[1:]) / 2) % (dash + gap) < dash
    vis = (s[:-1, 0] > -50) & (s[:-1, 0] < W + 50) & (s[:-1, 1] > -50) & (s[:-1, 1] < H + 50)
    idx = np.where(on & vis)[0]
    if len(idx) == 0: return
    lines = [np.array([s[i], s[i + 1]]) for i in idx]
    cv2.polylines(fr, [i16(l) for l in lines], False, col, th, cv2.LINE_AA, 4)


def wall_draw(fr, c, col, th):
    s = proj(WALL_R, c)
    cv2.polylines(fr, [i16(s)], False, col, th, cv2.LINE_AA, 4)
    seg = np.hypot(*np.diff(s, axis=0).T); cum = np.concatenate([[0], np.cumsum(seg)])
    sp = 22; k = 0
    for i in range(len(s) - 1):
        if cum[i] >= k * sp:
            k = int(cum[i] / sp) + 1
            if not (0 <= s[i, 0] < W and 0 <= s[i, 1] < H): continue
            d = s[i + 1] - s[i]; n = np.array([d[1], -d[0]]); nl = np.linalg.norm(n)
            if nl < 1e-6: continue
            n = n / nl * (th * 2.2)
            if n[1] > 0: n = -n
            cv2.line(fr, tuple(i16(s[i])), tuple(i16(s[i] + n)), col, th, cv2.LINE_AA, 4)


# ---------------- routes ----------------
class Route:
    def __init__(self, keys, smooth=True):
        pts = [G.P[k] if isinstance(k, str) else k for k in keys]
        w = catmull(pts, 16) if smooth and len(pts) > 2 else np.array(pts, float)
        self.w = resample(w, .02)
        d = np.hypot(np.diff(self.w[:, 0]) * KX, np.diff(self.w[:, 1])); self.cum = np.concatenate([[0], np.cumsum(d)]); self.L = self.cum[-1]

    def at(self, p):
        s = clamp(p) * self.L; i = int(np.searchsorted(self.cum, s)); i = min(max(i, 1), len(self.w) - 1)
        return self.w[i], self.w[i] - self.w[i - 1]

    def draw(self, fr, c, p, col, th, dashed=False, head=True):
        p = clamp(p)
        if p <= 0: return
        n = max(2, int(np.searchsorted(self.cum, p * self.L)) + 1)
        s = proj(self.w[:n], c)
        if dashed: dashes(fr, s, col, th, dash=th * 3.4, gap=th * 2.2)
        else: cv2.polylines(fr, [i16(s)], False, col, th, cv2.LINE_AA, 4)
        if head and n >= 3:
            e = s[-1]; d = s[-1] - s[max(0, n - 6)]; a = math.atan2(d[1], d[0]); L = th * 3.6
            tri = np.array([e + L * np.array([math.cos(a), math.sin(a)]) * .6,
                            e + L * np.array([math.cos(a + 2.5), math.sin(a + 2.5)]),
                            e + L * np.array([math.cos(a - 2.5), math.sin(a - 2.5)])])
            cv2.fillPoly(fr, [i16(tri)], col, cv2.LINE_AA, 4)


R = {
    'zhu': Route(['濠州', '滁州', '和州', '采石', '应天']),
    'north': Route(['应天', '淮安', '济南', '德州', '北京']),
    'jingnan': Route(['北京', (116.4, 38.6), '东昌', '徐州', '泗州', '瓜洲', '应天']),
    'capital': Route(['应天', (116.5, 36.5), '北京']),
    'canal': Route(G.CANAL, smooth=False),
    'zh': Route(['刘家港', (122.0, 28.5), '长乐', (114.0, 17.5), '占城', (108.8, 6.0), (108.5, -2.5), (110.5, -5.6), '爪哇', (108.0, -5.3),
                 (106.0, -3.0), '旧港', (105.6, 0.5), (104.4, 1.1), '满剌加', (99.6, 4.3), '苏门答剌', (90.0, 5.6), (81.5, 5.4), '锡兰',
                 (77.2, 7.4), (75.4, 9.8), '古里', (70.0, 17.0), (62.0, 23.4), (58.0, 24.9), '忽鲁谟斯']),
    'af': Route(['古里', (65.0, 10.0), (55.0, 8.0), (49.0, 4.0), '木骨都束', (42.6, -0.8), '麻林']),
    'wa1': Route([(111.2, 42.7), (112.4, 41.6), (113.25, 40.3)]),
    'wa2': Route([(114.4, 42.8), (114.9, 41.8), (115.0, 40.8)]),
    'wa3': Route([(118.9, 42.6), (118.1, 41.6), (117.6, 40.75)]),
    'go': Route(['北京', '居庸关', '宣府', (114.2, 40.45), '大同']),
    'back': Route(['大同', (114.2, 40.3), '宣府', '土木堡']),
    's1': Route(['马尼拉', (119.6, 18.8), (118.6, 22.6), '月港']),
    's2': Route(['长崎', (126.0, 30.0), (121.5, 26.6), '月港']),
    's3': Route(['月港', (118.6, 26.8), (119.6, 28.6)] + G.CANAL, smooth=True),
    'sw': Route(['沈阳', '抚顺', (124.0, 41.88)]),
    'sn': Route(['开原', (124.3, 42.25), (124.5, 41.95)]),
    'ss': Route(['清河', (124.5, 41.45), (124.72, 41.58)]),
    'se': Route(['宽甸', (124.98, 41.1), (124.92, 41.5)]),
    'li': Route(['西安', (110.4, 35.2), (111.5, 36.6), '太原', (112.9, 39.0), '大同', '宣府', '居庸关', '北京']),
    'qing': Route(['山海关', (118.3, 40.05), (117.2, 39.95), '北京']),
    'liback': Route(['北京', '保定', (113.4, 36.6), (110.6, 35.0), '西安']),
}
X_ENDS = {'sw': 76.3, 'sn': 76.8, 'ss': 77.3, 'se': 77.8}


# ---------------- sprites ----------------
CAP_SEAL = seal('京', 52, seed=31)
SHIP = M.SHIP
INFO_CARD_CACHE = {}


def info_card(title, sub, w=470):
    k = (title, sub)
    if k in INFO_CARD_CACHE: return INFO_CARD_CACHE[k]
    h = 132
    def fn(d, S):
        d.rectangle((0, 0, w * S - 1, h * S - 1), fill=INK + (255,))
        d.rectangle((3 * S, 3 * S, (w - 3) * S - 1, (h - 3) * S - 1), fill=(240, 230, 206, 255))
        d.rectangle((10 * S, 10 * S, (w - 10) * S - 1, (h - 10) * S - 1), outline=(150, 120, 80, 255), width=S)
        d.text((28 * S, 24 * S), title, font=font(SERIF_B, 46 * S), fill=RED + (255,))
        d.text((30 * S, 86 * S), sub, font=font(SANS_R, 27 * S), fill=INK + (255,))
    INFO_CARD_CACHE[k] = ss_sprite(w, h, fn, base=INK); return INFO_CARD_CACHE[k]


def cartouche():
    w, h = 940, 440
    def fn(d, S):
        d.rectangle((0, 0, w * S - 1, h * S - 1), fill=(236, 226, 202, 238))
        d.rectangle((6 * S, 6 * S, (w - 6) * S - 1, (h - 6) * S - 1), outline=INK + (255,), width=3 * S)
        d.rectangle((16 * S, 16 * S, (w - 16) * S - 1, (h - 16) * S - 1), outline=INK + (255,), width=S)
        for cx, cy in ((16, 16), (w - 16, 16), (16, h - 16), (w - 16, h - 16)):
            d.rectangle(((cx - 9) * S, (cy - 9) * S, (cx + 9) * S, (cy + 9) * S), fill=RED + (255,))
        d.text((w * S / 2, 168 * S), '大 明', font=font(SERIF_B, 190 * S), fill=INK + (255,), anchor='mm')
        d.text((w * S / 2, 318 * S), '一张地图里的二百七十六年', font=font(SERIF, 50 * S), fill=INK + (255,), anchor='mm')
        d.text((w * S / 2, 382 * S), '1368  —  1644', font=font(SANS_R, 34 * S), fill=DIM + (255,), anchor='mm')
    return ss_sprite(w, h, fn, base=(236, 226, 202))


CART = cartouche()
SEAL_BIG = seal('明', 120, rot=-5, seed=3)
END_CARD = None


# ---------------- labels ----------------
def nj_name(t): return '集庆' if t < 10.9 else ('应天' if t < 26.6 else '南京')
def bj_name(t): return '大都' if t < 16.0 else ('北平' if t < 25.9 else '北京')


# (name or fn, key, t_on, t_off, side, kind)
LABELS = [
    ('濠州', '濠州', 6.9, 14.2, 'l', 'city'), ('滁州', '滁州', 9.4, 14.0, 'l', 'small'), ('和州', '和州', 10.0, 14.0, 'l', 'small'),
    (nj_name, '应天', 10.8, 31.6, 'r', 'city'), (bj_name, '北京', 15.0, 31.6, 'r', 'city'),
    (nj_name, '应天', 45.8, 104.0, 'r', 'city'), (bj_name, '北京', 45.8, 104.0, 'r', 'city'),
    ('济南', '济南', 15.2, 17.6, 'r', 'small'), ('徐州', '徐州', 20.6, 25.2, 'l', 'small'), ('东昌', '东昌', 20.0, 25.2, 'l', 'small'),
    ('杭州', '杭州', 26.4, 30.0, 'r', 'small'),
    ('刘家港', '刘家港', 30.4, 45.6, 'r', 'city'),
    ('大同', '大同', 46.8, 57.9, 'l', 'city'), ('宣府', '宣府', 46.8, 57.9, 't', 'small'), ('居庸关', '居庸关', 49.6, 57.9, 'r', 'small'),
    ('月港', '月港', 58.8, 69.9, 'l', 'city'), ('马尼拉', '马尼拉', 59.4, 69.9, 'r', 'small'), ('长崎', '长崎', 59.4, 69.9, 'r', 'small'),
    ('沈阳', '沈阳', 70.4, 80.0, 'l', 'small'), ('开原', '开原', 70.4, 80.0, 'l', 'small'), ('清河', '清河', 74.6, 79.6, 'l', 'small'), ('宽甸', '宽甸', 74.6, 79.6, 'l', 'small'), ('赫图阿拉', '赫图阿拉', 70.8, 80.4, 'r', 'city'),
    ('山海关', '山海关', 70.4, 81.0, 'b', 'city'), ('米脂', '米脂', 82.6, 86.2, 'r', 'small'),
    ('西安', '西安', 82.0, 100.0, 'b', 'city'), ('太原', '太原', 88.6, 100.0, 'r', 'small'), ('大同', '大同', 89.6, 100.0, 'l', 'small'),
    ('山海关', '山海关', 94.4, 100.0, 'b', 'city'),
]
REGIONS = [('蒙 古', (106.5, 44.5), 0, 46.0), ('瓦 剌', (112.2, 41.75), 46.6, 58.0), ('后 金', (127.6, 43.6), 70.6, 88.0),
           ('朝 鲜', (127.3, 39.0), 0, TOTAL), ('日 本', (138.2, 37.2), 0, TOTAL), ('东 海', (125.5, 29.0), 0, TOTAL),
           ('南 海', (114.5, 16.0), 0, TOTAL), ('印 度 洋', (76.0, -2.0), 0, TOTAL), ('阿 拉 伯 海', (64.0, 14.5), 0, TOTAL),
           ('孟 加 拉 湾', (88.0, 14.5), 0, TOTAL), ('吕 宋', (123.6, 16.8), 58.5, 70.0)]


def label(fr, name, xy, side, a, kind, dk):
    if a <= 0.01: return
    ink = mix(INK, LIGHT, dk)
    big = kind == 'city'
    x, y = xy
    if not (-200 < x < W + 200 and -100 < y < H + 100): return
    r = 8 if big else 6
    cv2.circle(fr, (int(x), int(y)), int(r * min(1, a * 1.5)), ink, -1, cv2.LINE_AA)
    cv2.circle(fr, (int(x), int(y)), int(r + 4), mix(PAPER, (40, 30, 26), dk), 2, cv2.LINE_AA)
    s = tsprite(name, SERIF_B, 36 if big else 30, ink)
    off = {'r': (r + 10, 0, 'l'), 'l': (-r - 10, 0, 'r'), 'b': (0, r + 26, 'c'), 't': (0, -r - 26, 'c')}[side]
    blit(fr, s, x + off[0], y + off[1], a, anchor=off[2])


def win(t, t0, t1, fi=.4, fo=.4): return min(ez((t - t0) / fi), 1 - ez((t - (t1 - fo)) / fo))


# ---------------- HUD / captions ----------------
CHAPS = [(6.0, 18.0, '第一章  起兵', '元末 — 洪武 · 1352–1368'), (18.0, 30.0, '第二章  迁都', '建文 — 永乐 · 1399–1421'),
         (30.0, 46.0, '第三章  远航', '永乐 — 宣德 · 1405–1433'), (46.0, 58.0, '第四章  转折', '正统十四年 · 1449'),
         (58.0, 70.0, '第五章  白银', '隆庆 — 万历 · 1567–1582'), (70.0, 86.0, '第六章  内忧外患', '万历 — 崇祯 · 1616–1641'),
         (86.0, 100.0, '第七章  终章', '崇祯十七年 · 1644'), (100.0, TOTAL, '尾声', '1368 — 1644')]
YK = [(0, 1352), (10.3, 1352), (10.9, 1356), (13.7, 1356), (14.6, 1368), (18.4, 1368), (19.1, 1399), (22.2, 1399), (23.0, 1402),
      (26.0, 1402), (26.8, 1421), (30.3, 1421), (31.0, 1405), (35.0, 1405), (44.0, 1433), (46.3, 1433), (47.0, 1449), (58.4, 1449),
      (59.2, 1567), (62.6, 1567), (63.4, 1581), (70.3, 1581), (71.0, 1616), (74.2, 1616), (75.0, 1619), (78.4, 1619), (79.2, 1622),
      (81.8, 1622), (85.6, 1641), (86.3, 1641), (87.2, 1644), (TOTAL, 1644)]


def yearf(t):
    for (a, ya), (b, yb) in zip(YK[:-1], YK[1:]):
        if t <= b: return ya + (yb - ya) * ezio((t - a) / max(1e-6, b - a))
    return YK[-1][1]


TL_X0, TL_X1, TL_Y = 1240, 1800, 92
def yx(y): return TL_X0 + (y - 1368) / 276 * (TL_X1 - TL_X0)


def hud(fr, t, dk):
    ink = mix(INK, LIGHT, dk); dim = mix(DIM, (176, 164, 144), dk)
    for t0, t1, chap, era in CHAPS:
        a = win(t, t0, t1, .5, .35)
        if a <= 0: continue
        def bg(ov, ox, oy): ov[:] = mix((236, 228, 208), (24, 20, 18), dk)
        ovl(fr, (0, 30, 700, 200), .62 * a, bg)
        blit(fr, tsprite(era, SERIF_R, 32, dim), 112, 78, a, anchor='l')
        blit(fr, tsprite(chap, SERIF_B, 62, ink, spacing=8), 108, 144, a, anchor='l')
    a = clamp((t - 6.0) / .6) * (1 - ez((t - 100.5) / .6))
    if a <= 0: return
    y = yearf(t)
    line = mix((120, 108, 92), (150, 140, 124), dk)
    def fn(ov, ox, oy):
        ov[:] = mix((236, 228, 208), (24, 20, 18), dk)
        cv2.line(ov, (TL_X0 - ox, TL_Y - oy), (TL_X1 - ox, TL_Y - oy), line, 2, cv2.LINE_AA)
        for yv in (1368, 1400, 1450, 1500, 1550, 1600, 1644):
            x = int(yx(yv)) - ox; hh = 8 if yv in (1368, 1644) else 5
            cv2.line(ov, (x, TL_Y - hh - oy), (x, TL_Y + hh - oy), line, 2, cv2.LINE_AA)
        if y >= 1368: cv2.line(ov, (TL_X0 - ox, TL_Y - oy), (int(yx(y)) - ox, TL_Y - oy), RED, 3, cv2.LINE_AA)
    ovl(fr, (TL_X0 - 60, 30, TL_X1 + 60, 150), .62 * a, lambda ov, ox, oy: ov.__setitem__(slice(None), mix((236, 228, 208), (24, 20, 18), dk)))
    ovl(fr, (TL_X0 - 20, TL_Y - 16, TL_X1 + 20, TL_Y + 16), a, lambda ov, ox, oy: (
        cv2.line(ov, (TL_X0 - ox, TL_Y - oy), (TL_X1 - ox, TL_Y - oy), line, 2, cv2.LINE_AA),
        [cv2.line(ov, (int(yx(yv)) - ox, TL_Y - (8 if yv in (1368, 1644) else 5) - oy), (int(yx(yv)) - ox, TL_Y + (8 if yv in (1368, 1644) else 5) - oy), line, 2, cv2.LINE_AA) for yv in (1368, 1400, 1450, 1500, 1550, 1600, 1644)],
        cv2.line(ov, (TL_X0 - ox, TL_Y - oy), (int(yx(max(1368, y))) - ox, TL_Y - oy), RED, 3, cv2.LINE_AA) if y > 1368 else None))
    cx = yx(max(1368, y))
    cv2.circle(fr, (int(cx), TL_Y), 10, RED, -1, cv2.LINE_AA)
    blit(fr, tsprite('1368', SANS_R, 22, dim), TL_X0, TL_Y + 28, a)
    blit(fr, tsprite('1644', SANS_R, 22, dim), TL_X1, TL_Y + 28, a)
    blit(fr, tsprite(str(int(round(y))), SANS, 28, RED if dk < .5 else (232, 120, 96)), cx, TL_Y - 32, a)


CAPS = [
    (6.4, 10.3, '1352 年，濠州人朱元璋投奔红巾军，从此起兵。'),
    (10.4, 13.6, '他南下夺取滁州、和州，1356 年渡江攻下集庆，改名应天府。'),
    (13.7, 18.0, '1368 年，朱元璋在应天称帝，国号大明；同年北伐，攻克元大都。'),
    (18.3, 22.1, '1399 年，镇守北平的燕王朱棣起兵“靖难”，一路南下。'),
    (22.2, 25.9, '1402 年，燕军从瓜洲渡江攻入南京，朱棣即位，是为永乐帝。'),
    (26.0, 30.0, '1421 年迁都北京，疏通大运河，把江南漕粮源源运往京师。'),
    (30.3, 34.4, '1405 年，郑和率领庞大船队从刘家港启航。'),
    (34.5, 39.4, '船队经占城、爪哇，穿过马六甲海峡，驶入印度洋。'),
    (39.5, 45.8, '二十八年间七下西洋，最远抵达波斯湾与东非沿岸。'),
    (46.3, 50.0, '1449 年，瓦剌首领也先分路南犯，兵锋直指大同。'),
    (50.1, 54.3, '明英宗御驾亲征，回师途中在土木堡被围，全军溃败，英宗被俘。'),
    (54.4, 58.0, '于谦死守北京，击退瓦剌；此后明朝转入守势，大修长城。'),
    (58.4, 62.5, '1567 年隆庆开关，福建月港开放，此后美洲与日本白银大量流入。'),
    (62.6, 66.6, '万历初年，首辅张居正清丈田亩，推行一条鞭法，赋役折银征收。'),
    (66.7, 70.0, '白银沿运河汇往北京，国库一度充盈，史称“万历中兴”。'),
    (70.3, 74.1, '1616 年，努尔哈赤在辽东建立后金，两年后起兵反明。'),
    (74.2, 78.3, '1619 年萨尔浒之战，明军分四路进攻，被后金集中兵力逐一击破。'),
    (78.4, 81.7, '辽东大片土地相继失守，山海关成了京师的门户。'),
    (81.8, 86.0, '关内又逢连年大旱，饥民四起，李自成等起义军转战陕西、河南。'),
    (86.3, 90.1, '1644 年正月，李自成在西安建立大顺，随即挥师东进。'),
    (90.2, 94.6, '三月十九日，大顺军攻入北京，崇祯帝在煤山自缢，明朝灭亡。'),
    (94.7, 99.8, '山海关守将吴三桂引清军入关，击败大顺军，清军随即进占北京。'),
    (100.6, 105.2, '从濠州起兵到煤山自缢，大明走过了二百七十六年。'),
    (105.3, 109.4, '此后，南明政权又在南方延续了十余年。'),
]


def captions(fr, t):
    for t0, t1, text in CAPS:
        if not (t0 <= t <= t1): continue
        a = ez((t - t0) / .3) * (1 - ez((t - (t1 - .35)) / .3))
        s = tsprite(text, SANS, 44, CAPC)
        bw = s.shape[1] + 90; bh = 84; y0 = H - 50 - bh
        ovl(fr, (W / 2 - bw / 2, y0, W / 2 + bw / 2, y0 + bh), .78 * a, lambda ov, ox, oy: ov.__setitem__(slice(None), (22, 18, 15)))
        f = clamp((t - t0) * 20 / len(text))
        blit(fr, reveal(s, f), W / 2 - s.shape[1] / 2, y0 + bh / 2, a, anchor='l')


# ---------------- effects ----------------
def pulse(fr, xy, t, t0, col, r0=14, r1=80, dur=1.2):
    r = (t - t0) / dur
    if not (0 < r < 1): return
    x, y = int(xy[0]), int(xy[1]); rr = int(r0 + (r1 - r0) * r)
    ovl(fr, (x - rr - 6, y - rr - 6, x + rr + 6, y + rr + 6), 1 - r,
        lambda ov, ox, oy: cv2.circle(ov, (x - ox, y - oy), rr, col, 3, cv2.LINE_AA))


def xmark(fr, xy, k, col, size=22):
    if k <= 0: return
    x, y = xy; s = size * (1.5 - .5 * k)
    for a, b in (((-1, -1), (1, 1)), ((-1, 1), (1, -1))):
        cv2.line(fr, (int(x + a[0] * s), int(y + a[1] * s)), (int(x + b[0] * s), int(y + b[1] * s)), col, 6, cv2.LINE_AA)


def burst(fr, xy, t, t0, col):
    if t < t0: return
    k = ez((t - t0) / .35)
    x, y = xy
    for i in range(10):
        a = i * math.pi / 5 + .2; r0 = 18; r1 = 18 + 46 * k
        cv2.line(fr, (int(x + r0 * math.cos(a)), int(y + r0 * math.sin(a))), (int(x + r1 * math.cos(a)), int(y + r1 * math.sin(a))), col, 4, cv2.LINE_AA)
    pulse(fr, xy, t, t0, col, 20, 120, 1.0)


_rng = np.random.default_rng(21)
UNREST = []
while len(UNREST) < 70:
    lo, la = _rng.uniform(105.8, 115.0), _rng.uniform(32.6, 38.6)
    UNREST.append((lo, la, _rng.uniform(82.2, 85.4), _rng.uniform(0, 6)))


def particles(fr, route, c, t, t0, n, speed, col, r=5, fade_in=1.0):
    if t < t0: return
    a = clamp((t - t0) / fade_in)
    for k in range(n):
        u = (k / n + speed * (t - t0)) % 1.0
        if u > a: continue
        p, _ = route.at(u); s = P1(p, c)
        if not (-10 < s[0] < W + 10 and -10 < s[1] < H + 10): continue
        cv2.circle(fr, (int(s[0]), int(s[1])), r + 1, INK, -1, cv2.LINE_AA)
        cv2.circle(fr, (int(s[0]), int(s[1])), r, col, -1, cv2.LINE_AA)


# ---------------- frame ----------------
def darkness(t):
    return .85 * ez((t - 86.4) / 3.0) * (1 - ezio((t - 99.8) / 2.4))


def grow_mask(mask, c, center, rdeg):
    m = np.zeros_like(mask)
    s = P1(center, c); r = rdeg * c[2]
    if r > 0: cv2.circle(m, (int(s[0]), int(s[1])), int(min(r, 6000)), 255, -1)
    return cv2.bitwise_and(mask, m)


def frame(t):
    c = cam(t); dk = darkness(t)
    sea, land, ming, jur = lay(SEA, SEA_D, dk), lay(LAND, LAND_D, dk), lay(MINGL, MING_D, dk), lay(JURL, JUR_D, dk)
    fr = sea.copy()
    polys = [i16(proj(p, c)) for p in LANDS]
    wl1 = mix(mix((205, 203, 186), (238, 234, 222), .45), (30, 32, 36), dk); wl2 = mix(mix((205, 203, 186), (238, 234, 222), .75), (36, 38, 42), dk)
    cv2.polylines(fr, polys, True, wl1, 18, cv2.LINE_AA, 4)
    cv2.polylines(fr, polys, True, wl2, 8, cv2.LINE_AA, 4)
    lm = np.zeros((H, W), np.uint8); cv2.fillPoly(lm, polys, 255, cv2.LINE_8, 4)
    cv2.copyTo(land, lm, fr)
    # Ming territory
    mp = i16(proj(MING_A, c))
    mm = np.zeros((H, W), np.uint8); cv2.fillPoly(mm, [mp], 255, cv2.LINE_8, 4)
    if t < 16.6:
        if t < 13.8: mm = grow_mask(mm, c, G.P['应天'], 0.0)
        else: mm = grow_mask(mm, c, G.P['应天'], .55 + 30 * ezio((t - 13.8) / 2.8) ** 1.6)
    cv2.copyTo(ming, mm, fr)
    # Jurchen / Liaodong loss
    if 70.3 < t:
        ja = win(t, 70.6, TOTAL + 5, .8, .5)
        jm = np.zeros((H, W), np.uint8); cv2.fillPoly(jm, [i16(proj(JUR_A, c))], 255, cv2.LINE_8, 4)
        lm2 = np.zeros((H, W), np.uint8); cv2.fillPoly(lm2, [i16(proj(LIAO_A, c))], 255, cv2.LINE_8, 4)
        lm2 = grow_mask(lm2, c, G.P['赫图阿拉'], 4.5 * ezio((t - 78.6) / 2.0) if t > 78.6 else 0)
        jm = cv2.bitwise_or(jm, lm2)
        if ja < .999:
            blend = cv2.addWeighted(jur, ja, fr, 1 - ja, 0); cv2.copyTo(blend, jm, fr)
        else: cv2.copyTo(jur, jm, fr)
        cv2.polylines(fr, [i16(proj(JUR_A, c))], True, mix(ENEMY, (120, 140, 160), dk), 2, cv2.LINE_AA, 4)
    ink = mix(INK, (200, 188, 168), dk)
    # graticule
    gcol = mix((196, 186, 166), (52, 50, 50), dk)
    for lon in range(30, 150, 5):
        x = (lon - c[0]) * KX * c[2] + W / 2
        if 0 <= x < W: cv2.line(fr, (int(x), 0), (int(x), H), gcol, 1, cv2.LINE_AA)
    for lat in range(-30, 60, 5):
        y = (c[1] - lat) * c[2] + H / 2
        if 0 <= y < H: cv2.line(fr, (0, int(y)), (W, int(y)), gcol, 1, cv2.LINE_AA)
    cv2.polylines(fr, polys, True, ink, 2, cv2.LINE_AA, 4)
    # rivers
    rth = int(clamp(c[2] / 40, 2, 5))
    rc = mix((92, 120, 140), (90, 120, 140), dk)
    cv2.polylines(fr, [i16(proj(HH_R, c))], False, mix((176, 140, 72), (150, 120, 70), dk), rth, cv2.LINE_AA, 4)
    cv2.polylines(fr, [i16(proj(CJ_R, c))], False, rc, rth, cv2.LINE_AA, 4)
    # Ming border
    bcol = mix((150, 52, 44), (196, 92, 72), dk)
    if t >= 13.8 or t < 6:
        ba = 1.0 if t >= 16.6 or t < 6 else ez((t - 15.6) / 1.0)
        if ba > .02: dashes(fr, proj(BORDER_R, c), mix(LAND[540, 960].tolist() if False else (222, 212, 190), bcol, ba), 3, 12, 8)
    # Great wall
    wth = 3 if not (54.8 < t < 58.2) else int(3 + 3 * win(t, 55.0, 58.0, .6, .5))
    wall_draw(fr, c, mix(ink, (120, 40, 34), clamp((t - 54.8) / .6) * (1 - clamp((t - 57.6) / .6))), wth)
    # canal
    if 26.0 < t < 70.4 or t > 100.2:
        cp = ezio((t - 26.2) / 2.6) if t < 100 else 1
        R['canal'].draw(fr, c, cp, mix((48, 110, 150), (110, 160, 200), dk), max(3, rth), head=False)

    events(fr, t, c, dk)

    # region & sea labels
    for name, ll, t0, t1 in REGIONS:
        a = win(t, t0, t1, .8, .8)
        if a <= 0: continue
        s = P1(ll, c)
        sea_lbl = name.replace(' ', '') in ('东海', '南海', '印度洋', '阿拉伯海', '孟加拉湾')
        col = mix((112, 120, 128) if sea_lbl else (118, 104, 88), (150, 150, 150), dk)
        blit(fr, tsprite(name, SERIF, 40 if not sea_lbl else 34, col, spacing=4), s[0], s[1], a * (.85 if sea_lbl else .9))
    for name, key, t0, t1, side, kind in LABELS:
        a = win(t, t0, t1)
        if a <= 0: continue
        nm = name(t) if callable(name) else name
        label(fr, nm, P1(G.P[key], c), side, a, kind, dk)

    overlays(fr, t, c, dk)
    hud(fr, t, dk)
    captions(fr, t)
    # title / ending
    if t < 6.2:
        a = 1 - ez((t - 4.9) / .8)
        blit(fr, CART, W / 2, H / 2 - 10, a)
        if t > 1.6:
            k = ez((t - 1.6) / .22)
            blit(fr, SEAL_BIG, W / 2 + 380, H / 2 - 160, clamp((t - 1.6) / .08) * a, scale=1 + .5 * (1 - k))
    if t > 105.6:
        a = ez((t - 105.6) / .9)
        blit(fr, CART, 330, 640, a, scale=.56)
        if t > 106.4:
            k = ez((t - 106.4) / .22)
            blit(fr, SEAL_BIG, 330 + 230, 640 - 110, clamp((t - 106.4) / .08), scale=.56 * (1 + .5 * (1 - k)))
    if t < 1.0: fr = cv2.addWeighted(fr, ez(t / 1.0), np.zeros_like(fr), 1 - ez(t / 1.0), 0)
    if t > TOTAL - 1.4:
        e = ezio((t - (TOTAL - 1.4)) / 1.4); fr = cv2.addWeighted(fr, 1 - e, np.zeros_like(fr), e, 0)
    return fr


def events(fr, t, c, dk):
    # ch1
    OLD = mix(RED, (226, 206, 168), .55)
    def rc(t1): return RED if t < t1 else (OLD if t < 100.2 else mix(RED, PAPER, .3))
    def rth(t1, th): return th if t < t1 else (3 if t < 100.2 else 4)
    if (9.2 < t < 30.4) or t > 100.2: R['zhu'].draw(fr, c, ezio((t - 9.4) / 2.0) if t < 100 else 1, rc(18.2), rth(18.2, 5), head=t < 18.2 or t > 100.2)
    if (14.2 < t < 30.4) or t > 100.2: R['north'].draw(fr, c, ezio((t - 14.4) / 1.8) if t < 100 else 1, rc(18.2), rth(18.2, 5), head=t < 18.2 or t > 100.2)
    if 6.8 < t < 9: pulse(fr, P1(G.P['濠州'], c), t, 7.0, RED)
    pulse(fr, P1(G.P['应天'], c), t, 11.3, RED, 16, 110, 1.4)
    pulse(fr, P1(G.P['北京'], c), t, 16.1, RED, 14, 80, 1.2)
    # ch2
    if 19.8 < t:
        if t < 30.4 or t > 100.2: R['jingnan'].draw(fr, c, ezio((t - 19.9) / 3.4) if t < 100 else 1, rc(30.2), rth(30.2, 6), head=t < 30.2 or t > 100.2)
    pulse(fr, P1(G.P['北京'], c), t, 18.6, RED, 14, 90, 1.3)
    pulse(fr, P1(G.P['应天'], c), t, 23.4, RED, 14, 110, 1.4)
    # capital marker
    cap_pos = None
    if 14.3 < t < 26.2: cap_pos = G.P['应天']
    elif 26.2 <= t < 28.2: cap_pos = tuple(R['capital'].at(ezio((t - 26.2) / 2.0))[0])
    elif 28.2 <= t < 93.4: cap_pos = G.P['北京']
    if cap_pos is not None and not (30.6 < t < 46.0 and False):
        s = P1(cap_pos, c); a = ez((t - 14.3) / .3) * (1 - ez((t - 92.9) / .5))
        if 26.2 <= t < 28.2: R['capital'].draw(fr, c, ezio((t - 26.2) / 2.0), GOLD, 3, dashed=True, head=False)
        blit(fr, CAP_SEAL, s[0] - 34, s[1] - 36, a)
    # ch3 Zheng He
    if 31.2 < t < 46.0:
        p = ezio((t - 32.0) / 9.6) ** 1.05
        R['zh'].draw(fr, c, p, RED, 4, dashed=True, head=False)
        pa = ezio((t - 40.0) / 4.2)
        if pa > 0: R['af'].draw(fr, c, pa, RED, 4, dashed=True, head=False)
        stops = ['长乐', '占城', '爪哇', '旧港', '满剌加', '苏门答剌', '锡兰', '古里', '忽鲁谟斯']
        sides = {'长乐': 'r', '占城': 'r', '爪哇': 'b', '旧港': 'l', '满剌加': 'r', '苏门答剌': 't', '锡兰': 'b', '古里': 'l', '忽鲁谟斯': 't'}
        for k in stops:
            w = G.P[k]; d = np.hypot((R['zh'].w[:, 0] - w[0]) * KX, R['zh'].w[:, 1] - w[1]); u = R['zh'].cum[int(np.argmin(d))] / R['zh'].L
            if p >= u - .002:
                label(fr, k, P1(w, c), sides[k], ez((p - u) * 30) * win(t, 0, 45.9), 'small', dk)
        for k, side in (('木骨都束', 'l'), ('麻林', 'l')):
            w = G.P[k]; d = np.hypot((R['af'].w[:, 0] - w[0]) * KX, R['af'].w[:, 1] - w[1]); u = R['af'].cum[int(np.argmin(d))] / R['af'].L
            if pa >= u - .002: label(fr, k, P1(w, c), side, ez((pa - u) * 20) * win(t, 0, 45.9), 'small', dk)
        hp, _ = R['zh'].at(max(p, .0005)); s = P1(hp, c)
        sa = win(t, 31.4, 45.6, .5, .5)
        blit(fr, SHIP, s[0], s[1] - 6 + 4 * math.sin(t * 3), sa, scale=.5 if c[2] < 60 else .62, anchor='b')
        if pa > 0.01:
            hp2, _ = R['af'].at(pa); s2 = P1(hp2, c)
            blit(fr, SHIP, s2[0], s2[1] - 6 + 4 * math.sin(t * 3 + 1), sa, scale=.42, anchor='b')
    # ch4 Tumu
    if 47.0 < t < 58.2:
        ea = 1 - ez((t - 57.6) / .5)
        for i, k in enumerate(('wa1', 'wa2', 'wa3')):
            R[k].draw(fr, c, ezio((t - 47.4 - i * .3) / 1.8) * (1 if ea > .5 else 1), ENEMY if ea > .5 else mix(ENEMY, PAPER, .5), 7)
        if t > 50.2: R['go'].draw(fr, c, ezio((t - 50.3) / 1.6), RED, 6)
        if t > 51.9: R['back'].draw(fr, c, ezio((t - 52.0) / 1.2), RED, 6, dashed=True)
        tm = P1(G.P['土木堡'], c)
        if t > 53.2:
            burst(fr, tm, t, 53.2, (150, 30, 24)); xmark(fr, tm, ez((t - 53.2) / .25), (120, 24, 20), 26)
            label(fr, '土木堡', tm, 'b', ez((t - 53.3) / .4) * ea, 'city', dk)
        if t > 54.6:
            bj = P1(G.P['北京'], c); a = win(t, 54.6, 58.0, .4, .4)
            ovl(fr, (bj[0] - 80, bj[1] - 80, bj[0] + 80, bj[1] + 80), a,
                lambda ov, ox, oy: cv2.circle(ov, (int(bj[0] - ox), int(bj[1] - oy)), int(46 + 4 * math.sin(t * 5)), GOLD, 5, cv2.LINE_AA))
            blit(fr, tsprite('北京保卫战 · 于谦', SANS, 30, (120, 84, 20)), bj[0] + 60, bj[1] + 46, a, anchor='l')
    # ch5 silver
    if 59.0 < t < 70.2:
        sa = 1 - ez((t - 69.6) / .5)
        for k, t0 in (('s1', 59.4), ('s2', 59.8)):
            R[k].draw(fr, c, ezio((t - t0) / 1.4), mix((130, 130, 140), PAPER, 1 - sa), 2, dashed=True, head=False)
            if sa > .5: particles(fr, R[k], c, t, t0, 9, .22, SILVER, 6)
        if t > 62.8:
            R['s3'].draw(fr, c, ezio((t - 63.0) / 2.2), mix((130, 130, 140), PAPER, 1 - sa), 2, dashed=True, head=False)
            if sa > .5: particles(fr, R['s3'], c, t, 63.0, 22, .08, SILVER, 6, fade_in=2.2)
        if t > 63.4:
            blit(fr, info_card('一条鞭法', '赋役合并 · 一律折银征收'), 340, 330, win(t, 63.4, 70.0, .5, .5))
        if t > 67.0:
            bj = P1(G.P['北京'], c); a = win(t, 67.0, 70.0, .4, .4)
            ovl(fr, (bj[0] - 70, bj[1] - 70, bj[0] + 70, bj[1] + 70), a,
                lambda ov, ox, oy: cv2.circle(ov, (int(bj[0] - ox), int(bj[1] - oy)), int(36 + 5 * math.sin(t * 4)), GOLD, 5, cv2.LINE_AA))
            blit(fr, tsprite('太仓库充盈', SANS, 28, (120, 84, 20)), bj[0] + 56, bj[1] + 40, a, anchor='l')
    # ch6 Sarhu
    if 74.0 < t < 80.6:
        a6 = 1 - ez((t - 80.0) / .5)
        for k, t0 in (('sw', 74.6), ('sn', 74.9), ('ss', 75.2), ('se', 75.5)):
            te = X_ENDS[k]
            R[k].draw(fr, c, ezio((t - t0) / 1.4), RED if t < te else mix(RED, PAPER, .45), 6)
            if t > te:
                e, _ = R[k].at(1.0); xmark(fr, P1(e, c), ez((t - te) / .25) * a6, (90, 24, 20), 16)
        if t > 76.0:
            h = P1(G.P['赫图阿拉'], c); pulse(fr, h, t, 76.2, ENEMY, 16, 100, 1.2)
        label(fr, '萨尔浒', P1(G.P['萨尔浒'], c), 't', win(t, 74.4, 80.4), 'small', dk)
    if 82.0 < t < 86.6:
        ua = 1 - ez((t - 86.0) / .5)
        for lo, la, t0, ph in UNREST:
            if t < t0: continue
            s = P1((lo, la), c); fl = .55 + .45 * math.sin(t * 6 + ph)
            r = int(5 + 4 * ez((t - t0) / .3))
            cv2.circle(fr, (int(s[0]), int(s[1])), r, mix(mix((224, 196, 150), (186, 36, 26), fl), (230, 206, 160), 1 - ua), -1, cv2.LINE_AA)
        pulse(fr, P1(G.P['米脂'], c), t, 82.8, REBEL, 14, 90, 1.3)
    # ch7 1644
    if 88.4 < t < 104:
        R['li'].draw(fr, c, ezio((t - 88.6) / 4.2) if t < 100 else 1, REBEL if t < 100 else mix(REBEL, PAPER, .4), 7)
        pulse(fr, P1(G.P['西安'], c), t, 87.0, REBEL, 14, 100, 1.4)
    if t > 93.0 and t < 100.2:
        bj = P1(G.P['北京'], c); burst(fr, bj, t, 93.0, (226, 92, 60))
        blit(fr, tsprite('崇祯自缢 · 明亡', SERIF_B, 38, (236, 120, 96)), bj[0] + 30, bj[1] + 78, win(t, 93.3, 100.0, .4, .4), anchor='l')
    if 95.0 < t < 104:
        R['qing'].draw(fr, c, ezio((t - 95.6) / 2.0) if t < 100 else 1, (120, 160, 196) if t < 100 else mix(ENEMY, PAPER, .4), 7)
        s = P1(G.P['山海关'], c)
        blit(fr, tsprite('吴三桂 · 清军', SANS, 30, (150, 180, 210)), s[0] + 20, s[1] - 44, win(t, 95.0, 100.0, .4, .4), anchor='l')
    if 97.6 < t < 100.2:
        R['liback'].draw(fr, c, ezio((t - 97.7) / 2.0), mix(REBEL, (40, 30, 26), .35), 4, dashed=True)
    # recap
    if t > 100.2:
        ra = ez((t - 100.4) / 1.2)
        for k, col in (('zh', RED), ('go', RED), ('back', RED), ('li', REBEL), ('qing', ENEMY)):
            R[k].draw(fr, c, ra, mix(col, PAPER, .35), 3, dashed=k in ('zh', 'back'), head=k != 'zh')


RECAP = [(1368, '应天', (-1, -1)), (1421, '北京', (-1, -1)), (1449, '土木堡', (-1, 1)), (1567, '月港', (1, 0)), (1619, '萨尔浒', (1, 1)), (1644, '北京', (1, 1))]


def overlays(fr, t, c, dk):
    if 31.6 < t < 46.0:
        a = win(t, 33.0, 45.6, .6, .5)
        blit(fr, info_card('七下西洋', '首航宝船 62 艘 · 约 2.7 万人'), 1000, 268, a)
    if 101.0 < t:
        for i, (y, key, (dx, dy)) in enumerate(RECAP):
            k = ez((t - 101.2 - i * .45) / .35)
            if k <= 0: continue
            s = P1(G.P[key], c); x = s[0] + dx * 70; yy = s[1] + dy * 46
            chip = tsprite(str(y), SANS, 30, PAPER)
            w = chip.shape[1] - 12
            ovl(fr, (x - w / 2 - 8, yy - 22, x + w / 2 + 8, yy + 22), k, lambda ov, ox, oy: ov.__setitem__(slice(None), RED if y in (1449, 1619, 1644) else GOLD))
            blit(fr, chip, x, yy, k)


def render(a, b, name):
    n0, n1 = int(round(a * FPS)), int(round(b * FPS)); tmp = f'{OUT}/{name}.tmp.mp4'
    p = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                          '-c:v', 'libx264', '-crf', '19', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', '-r', str(FPS), tmp], stdin=subprocess.PIPE)
    for i in range(n0, n1): p.stdin.write(frame(i / FPS).tobytes())
    p.stdin.close()
    if p.wait() == 0: os.replace(tmp, f'{OUT}/{name}.mp4')
    else: print('FAIL', name)


SEGS = [(0, 18), (18, 30), (30, 46), (46, 58), (58, 70), (70, 86), (86, 100), (100, TOTAL)]

if __name__ == '__main__':
    if sys.argv[1] == 'still':
        for ts in sys.argv[2:]:
            t = float(ts); Image.fromarray(frame(t)).save(f'{OUT}/st_{t:06.2f}.jpg', quality=85)
    elif sys.argv[1] == 'render':
        for s in sys.argv[2:]:
            i = int(s); render(SEGS[i][0], SEGS[i][1], f'seg{i}')
