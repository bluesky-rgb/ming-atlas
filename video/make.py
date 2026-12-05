import sys, os, math, subprocess
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1920, 1080, 30
from pathlib import Path as _P
_HERE = _P(__file__).resolve().parent
OUT = str(_HERE / 'out' / 'v1'); os.makedirs(OUT, exist_ok=True)
FD = '/usr/share/fonts/opentype/noto/'
SERIF_B = FD + 'NotoSerifCJK-Black.ttc'
SERIF = FD + 'NotoSerifCJK-Bold.ttc'
SERIF_R = FD + 'NotoSerifCJK-Regular.ttc'
SANS = FD + 'NotoSansCJK-Medium.ttc'
SANS_R = FD + 'NotoSansCJK-Regular.ttc'
PAPER = (233, 223, 200); INK = (42, 36, 32); RED = (163, 45, 45); GOLD = (172, 122, 40)
DIM = (122, 110, 94); CAPC = (242, 204, 112); LIGHT = (232, 220, 196)


def clamp(x, a=0., b=1.): return max(a, min(b, x))
def ez(x): x = clamp(x); return 1 - (1 - x) ** 3
def ezio(x): x = clamp(x); return x * x * (3 - 2 * x)
def mix(a, b, k): return tuple(int(round(a[i] * (1 - k) + b[i] * k)) for i in range(3))


_fc = {}
def font(path, size):
    k = (path, size)
    if k not in _fc: _fc[k] = ImageFont.truetype(path, size, index=2)
    return _fc[k]


_tc = {}
def tsprite(text, path, size, color, spacing=0):
    k = (text, path, size, color, spacing)
    if k in _tc: return _tc[k]
    f = font(path, size)
    widths = [f.getlength(ch) for ch in text]
    tw = int(sum(widths) + spacing * max(0, len(text) - 1)) + 2
    asc, desc = f.getmetrics(); th = asc + desc
    pad = 10
    im = Image.new('RGBA', (tw + 2 * pad, th + 2 * pad), color + (0,))
    d = ImageDraw.Draw(im)
    x = pad
    for ch, w in zip(text, widths):
        d.text((x, pad), ch, font=f, fill=color + (255,)); x += w + spacing
    a = np.array(im); _tc[k] = a; return a


def vtext(text, path, size, color, gap=4):
    sp = [tsprite(ch, path, size, color) for ch in text]
    w = max(s.shape[1] for s in sp); hh = sum(s.shape[0] - 20 + gap for s in sp) + 20
    out = np.zeros((hh, w, 4), np.uint8); out[..., :3] = color
    y = 0
    for s in sp:
        x = (w - s.shape[1]) // 2
        reg = out[y:y + s.shape[0], x:x + s.shape[1]]
        reg[...] = np.maximum(reg, s) if False else np.where(s[..., 3:4] > reg[..., 3:4], s, reg)
        y += s.shape[0] - 20 + gap
    return out


def blit(fr, spr, x, y, alpha=1., scale=1., anchor='c'):
    if alpha <= 0.003: return
    if scale != 1:
        h, w = spr.shape[:2]; nw, nh = max(1, int(w * scale)), max(1, int(h * scale))
        spr = cv2.resize(spr, (nw, nh), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    h, w = spr.shape[:2]
    if anchor == 'c': x0, y0 = x - w / 2, y - h / 2
    elif anchor == 'l': x0, y0 = x, y - h / 2
    elif anchor == 'r': x0, y0 = x - w, y - h / 2
    elif anchor == 'tl': x0, y0 = x, y
    elif anchor == 'b': x0, y0 = x - w / 2, y - h
    x0, y0 = int(round(x0)), int(round(y0))
    fx0, fy0 = max(0, x0), max(0, y0); fx1, fy1 = min(W, x0 + w), min(H, y0 + h)
    if fx1 <= fx0 or fy1 <= fy0: return
    s = spr[fy0 - y0:fy1 - y0, fx0 - x0:fx1 - x0]
    a = s[..., 3:4].astype(np.float32) * (min(1., alpha) / 255.)
    reg = fr[fy0:fy1, fx0:fx1].astype(np.float32)
    fr[fy0:fy1, fx0:fx1] = (reg * (1 - a) + s[..., :3].astype(np.float32) * a).astype(np.uint8)


def reveal(s, f, soft=50):
    w = s.shape[1]; cut = int(w * f)
    if cut >= w: return s
    if cut <= 0: return s[:, :1] * 0
    o = s[:, :cut].copy(); k = min(soft, cut)
    o[:, -k:, 3] = (o[:, -k:, 3].astype(np.float32) * np.linspace(1, 0, k)[None, :]).astype(np.uint8)
    return o


def ovl(fr, box, a, fn):
    x0, y0, x1, y1 = [int(v) for v in box]
    x0 = max(0, x0); y0 = max(0, y0); x1 = min(W, x1); y1 = min(H, y1)
    if a <= 0.003 or x1 <= x0 or y1 <= y0: return
    sub = fr[y0:y1, x0:x1]; ov = sub.copy(); fn(ov, x0, y0)
    fr[y0:y1, x0:x1] = ov if a >= .999 else cv2.addWeighted(ov, a, sub, 1 - a, 0)


def ss_sprite(w, h, fn, base=(0, 0, 0), S=2):
    im = Image.new('RGBA', (w * S, h * S), base + (0,)); d = ImageDraw.Draw(im); fn(d, S)
    return np.array(im.resize((w, h), Image.LANCZOS))


# ---------------- backgrounds ----------------
def make_paper(seed=1):
    rng = np.random.default_rng(seed)
    base = np.ones((H, W, 3), np.float32) * np.array(PAPER, np.float32)
    low = cv2.resize(rng.normal(0, 1, (18, 32)).astype(np.float32), (W, H), interpolation=cv2.INTER_CUBIC)
    mid = cv2.resize(rng.normal(0, 1, (90, 160)).astype(np.float32), (W, H), interpolation=cv2.INTER_CUBIC)
    grain = rng.normal(0, 1, (H, W)).astype(np.float32)
    n = low * 7 + mid * 3 + grain * 3
    base += n[..., None] * np.array([1, .95, .85], np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    r = ((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2
    base *= (1 - .17 * r)[..., None]
    img = base.clip(0, 255).astype(np.uint8)
    fib = img.copy()
    for i in range(160):
        x, y = rng.integers(0, W), rng.integers(0, H); L = rng.integers(20, 90); ang = rng.uniform(0, np.pi)
        c = tuple(int(v) for v in (np.array(PAPER) - rng.integers(14, 30)))
        cv2.line(fib, (int(x), int(y)), (int(x + L * np.cos(ang)), int(y + L * np.sin(ang))), c, 1, cv2.LINE_AA)
    return cv2.addWeighted(fib, .45, img, .55, 0)


PAPERBG = make_paper()
DARKBG = (PAPERBG.astype(np.float32) * np.array([30 / 233, 25 / 223, 22 / 200], np.float32)).astype(np.uint8)


def base_bg(d):
    if d <= 0.002: return PAPERBG.copy()
    if d >= .998: return DARKBG.copy()
    return cv2.addWeighted(DARKBG, d, PAPERBG, 1 - d, 0)


# ---------------- sprites ----------------
def seal(chars, size, rot=0, seed=3):
    S = 2; s = size * S
    im = Image.new('RGBA', (s, s), RED + (0,)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=int(s * .08), fill=RED + (255,))
    m = int(s * .07)
    d.rounded_rectangle((m, m, s - 1 - m, s - 1 - m), radius=int(s * .05), outline=PAPER + (255,), width=max(2, int(s * .025)))
    if len(chars) == 1:
        d.text((s / 2, s / 2 - s * .03), chars, font=font(SERIF_B, int(s * .6)), fill=PAPER + (255,), anchor='mm')
    else:
        f = font(SERIF_B, int(s * .34))
        d.text((s / 2, s * .3), chars[0], font=f, fill=PAPER + (255,), anchor='mm')
        d.text((s / 2, s * .68), chars[1], font=f, fill=PAPER + (255,), anchor='mm')
    a = np.array(im)
    rng = np.random.default_rng(seed)
    holes = cv2.resize(rng.random((s // 8, s // 8)).astype(np.float32), (s, s), interpolation=cv2.INTER_LINEAR) > .8
    grain = rng.random((s, s)) > .965
    a[..., 3] = np.where(holes | grain, (a[..., 3] * .3).astype(np.uint8), a[..., 3])
    im = Image.fromarray(a)
    if rot: im = im.rotate(rot, resample=Image.BICUBIC, expand=True)
    return np.array(im.resize((im.width // S, im.height // S), Image.LANCZOS))


def city(w, h, wall, dark, roof):
    def fn(d, S):
        P = lambda pts: [(x * S, y * S) for x, y in pts]
        top = h - 150
        d.rectangle(P([(0, top), (w, h)]), fill=wall)
        for x in range(0, w, 40): d.rectangle(P([(x, top - 20), (x + 24, top)]), fill=wall)
        for yy in range(top + 30, h, 30): d.line(P([(0, yy), (w, yy)]), fill=dark, width=S)
        for row, yy in enumerate(range(top, h, 30)):
            for x in range((row % 2) * 40, w, 80): d.line(P([(x, yy), (x, yy + 30)]), fill=dark, width=S)
        cx = w / 2
        d.rectangle(P([(cx - 64, h - 92), (cx + 64, h)]), fill=dark)
        d.ellipse(P([(cx - 64, h - 156), (cx + 64, h - 28)]), fill=dark)
        b = top - 20
        d.rectangle(P([(cx - 240, b - 26), (cx + 240, b)]), fill=wall)
        d.rectangle(P([(cx - 175, b - 100), (cx + 175, b - 26)]), fill=dark)
        for x in range(-150, 151, 50): d.rectangle(P([(cx + x - 6, b - 100), (cx + x + 6, b - 26)]), fill=wall)
        d.polygon(P([(cx - 270, b - 88), (cx - 205, b - 112), (cx - 155, b - 160), (cx + 155, b - 160),
                     (cx + 205, b - 112), (cx + 270, b - 88), (cx + 195, b - 100), (cx - 195, b - 100)]), fill=roof)
        d.rectangle(P([(cx - 120, b - 212), (cx + 120, b - 160)]), fill=dark)
        for x in range(-100, 101, 50): d.rectangle(P([(cx + x - 5, b - 212), (cx + x + 5, b - 160)]), fill=wall)
        d.polygon(P([(cx - 195, b - 200), (cx - 145, b - 218), (cx - 105, b - 264), (cx + 105, b - 264),
                     (cx + 145, b - 218), (cx + 195, b - 200), (cx + 135, b - 210), (cx - 135, b - 210)]), fill=roof)
        d.rectangle(P([(cx - 112, b - 274), (cx + 112, b - 262)]), fill=roof)
        d.polygon(P([(cx - 128, b - 286), (cx - 112, b - 274), (cx - 100, b - 274)]), fill=roof)
        d.polygon(P([(cx + 128, b - 286), (cx + 112, b - 274), (cx + 100, b - 274)]), fill=roof)
    return ss_sprite(w, h, fn, base=wall[:3])


CITY_DAY = city(1500, 470, (124, 110, 94, 255), (78, 68, 58, 255), (44, 38, 33, 255))
CITY_NIGHT = city(1920, 470, (14, 11, 10, 255), (6, 5, 5, 255), (10, 8, 7, 255))


def ship_sprite():
    w, h = 200, 190
    def fn(d, S):
        P = lambda pts: [(x * S, y * S) for x, y in pts]
        for mx, top in ((62, 18), (104, 4), (146, 30)):
            d.rectangle(P([(mx - 2, top), (mx + 2, 132)]), fill=INK + (255,))
        for mx, top, sw in ((62, 26, 44), (104, 12, 50), (146, 38, 40)):
            d.polygon(P([(mx - sw / 2, top), (mx + sw / 2, top + 4), (mx + sw / 2 + 4, 118), (mx - sw / 2 - 2, 118)]), fill=(176, 70, 48, 255))
            for k in range(1, 6):
                yy = top + k * (118 - top) / 6
                d.line(P([(mx - sw / 2 - 1, yy), (mx + sw / 2 + 2, yy)]), fill=(110, 40, 28, 255), width=2 * S)
        d.polygon(P([(2, 116), (30, 128), (160, 128), (196, 104), (186, 140), (160, 166), (44, 166), (16, 146)]), fill=(96, 62, 38, 255))
        d.line(P([(20, 140), (180, 136)]), fill=(60, 38, 22, 255), width=2 * S)
        d.line(P([(30, 152), (168, 150)]), fill=(60, 38, 22, 255), width=2 * S)
    return ss_sprite(w, h, fn, base=INK)


SHIP = ship_sprite()


def book(variant):
    cols = [(198, 158, 86), (186, 146, 78), (206, 170, 98)]
    c = cols[variant % 3]
    def fn(d, S):
        P = lambda pts: [(x * S, y * S) for x, y in pts]
        d.rectangle(P([(0, 0), (80, 112)]), fill=(120, 88, 44, 255))
        d.rectangle(P([(2, 2), (78, 110)]), fill=c + (255,))
        d.rectangle(P([(12, 10), (30, 74)]), fill=(232, 222, 194, 255))
        for k in range(5): d.line(P([(16, 18 + k * 11), (26, 18 + k * 11)]), fill=INK + (255,), width=2 * S)
        for yy in (14, 42, 70, 98): d.line(P([(70, yy - 6), (70, yy + 6)]), fill=(90, 64, 30, 255), width=2 * S)
        d.line(P([(66, 2), (66, 110)]), fill=(150, 112, 56, 255), width=S)
    return ss_sprite(80, 112, fn, base=c)


BOOKS = [book(i) for i in range(3)]


def card(text, w, h, fill, border, bw, tcol, tsize, path=SERIF_B):
    def fn(d, S):
        d.rectangle((0, 0, w * S - 1, h * S - 1), fill=border + (255,))
        d.rectangle((bw * S, bw * S, (w - bw) * S - 1, (h - bw) * S - 1), fill=fill + (255,))
        d.rectangle(((bw + 8) * S, (bw + 8) * S, (w - bw - 8) * S - 1, (h - bw - 8) * S - 1), outline=border + (255,), width=S)
        d.text((w * S / 2, h * S / 2 - tsize * S * .06), text, font=font(path, tsize * S), fill=tcol + (255,), anchor='mm')
    return ss_sprite(w, h, fn, base=fill)


def cracks(seed, origins, branches=7, steps=34, step=22, spread=.35):
    rng = np.random.default_rng(seed); out = []
    for ox, oy in origins:
        for b in range(branches):
            ang = b / branches * 2 * np.pi + rng.uniform(-.3, .3)
            pts = [(ox, oy)]; x, y = ox, oy
            for s in range(steps):
                ang += rng.uniform(-spread, spread); x += np.cos(ang) * step; y += np.sin(ang) * step * .8
                pts.append((x, y))
                if s > 6 and rng.random() < .12:
                    a2 = ang + rng.choice([-1, 1]) * rng.uniform(.5, 1.1); sub = [(x, y)]; x2, y2 = x, y
                    for _ in range(rng.integers(4, 10)):
                        a2 += rng.uniform(-spread, spread); x2 += np.cos(a2) * step * .8; y2 += np.sin(a2) * step * .65
                        sub.append((x2, y2))
                    out.append((len(pts) / steps, np.array(sub, np.int32)))
            out.append((0, np.array(pts, np.int32)))
    return out


def draw_cracks(fr, cr, q, col, th):
    for start, pts in cr:
        if q <= start: continue
        local = (q - start) / max(1e-3, 1 - start)
        n = int(len(pts) * clamp(local))
        if n >= 2: cv2.polylines(fr, [pts[:n]], False, col, th, cv2.LINE_AA)


CR6 = cracks(7, [(960, 450)], branches=9, steps=36)
CR8 = cracks(11, [(300, 200), (1650, 830), (1700, 220)], branches=5, steps=24, step=20)


def bez(p0, p1, p2, n=300):
    u = np.linspace(0, 1, n)[:, None]
    return (1 - u) ** 2 * np.array(p0) + 2 * (1 - u) * u * np.array(p1) + u * u * np.array(p2)


def catmull(pts, n=50):
    P = [pts[0]] + pts + [pts[-1]]; out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = map(lambda v: np.array(v, float), (P[i - 1], P[i], P[i + 1], P[i + 2]))
        for k in range(n):
            u = k / n
            out.append(.5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u + (-p0 + 3 * p1 - 3 * p2 + p3) * u ** 3))
    out.append(np.array(pts[-1], float)); return np.array(out)


def dashed(fr, pts, upto, col, th, dash=22, gap=14):
    seg = np.hypot(*np.diff(pts, axis=0).T); cum = np.concatenate([[0], np.cumsum(seg)]); L = cum[-1] * clamp(upto)
    head = pts[0]; dirv = pts[1] - pts[0]
    for i in range(len(pts) - 1):
        if cum[i] >= L: break
        s1 = min(cum[i + 1], L); f = (s1 - cum[i]) / max(1e-6, seg[i])
        p1 = pts[i] + (pts[i + 1] - pts[i]) * f
        if ((cum[i] + s1) / 2) % (dash + gap) < dash:
            cv2.line(fr, tuple(int(v) for v in pts[i]), tuple(int(v) for v in p1), col, th, cv2.LINE_AA)
        head = p1; dirv = pts[i + 1] - pts[i]
    return head, dirv


# ---------------- HUD & caption ----------------
TL_X0, TL_X1, TL_Y = 1240, 1800, 92
def yx(y): return TL_X0 + (y - 1368) / 276 * (TL_X1 - TL_X0)


def hud(fr, chap, era, year, a, dark=0.):
    if a <= 0: return
    ink = mix(INK, LIGHT, dark); dim = mix(DIM, (176, 164, 144), dark); line = mix((150, 138, 118), (120, 110, 96), dark)
    blit(fr, tsprite(era, SERIF_R, 32, dim), 112, 84, a, anchor='l')
    blit(fr, tsprite(chap, SERIF_B, 64, ink, spacing=8), 108, 152, a, anchor='l')
    if year is None: return
    def fn(ov, ox, oy):
        cv2.line(ov, (TL_X0 - ox, TL_Y - oy), (TL_X1 - ox, TL_Y - oy), line, 2, cv2.LINE_AA)
        for yv in (1368, 1400, 1450, 1500, 1550, 1600, 1644):
            x = int(yx(yv)) - ox; hh = 8 if yv in (1368, 1644) else 5
            cv2.line(ov, (x, TL_Y - hh - oy), (x, TL_Y + hh - oy), line, 2, cv2.LINE_AA)
        cv2.circle(ov, (int(yx(year)) - ox, TL_Y - oy), 10, RED if dark < .5 else (214, 84, 66), -1, cv2.LINE_AA)
    ovl(fr, (TL_X0 - 20, TL_Y - 20, TL_X1 + 20, TL_Y + 20), a, fn)
    blit(fr, tsprite('1368', SANS_R, 22, dim), TL_X0, TL_Y + 30, a)
    blit(fr, tsprite('1644', SANS_R, 22, dim), TL_X1, TL_Y + 30, a)
    blit(fr, tsprite(str(int(round(year))), SANS, 26, RED if dark < .5 else (226, 110, 90)), yx(year), TL_Y - 32, a)


def caption(fr, text, t, T):
    if not text: return
    lines = text.split('\n'); t0 = .7
    a = ez((t - t0) / .35) * (1 - ez((t - (T - .6)) / .45))
    if a <= 0: return
    sprs = [tsprite(l, SANS, 44, CAPC) for l in lines]
    prog = (t - t0) * 17
    lh = 64; bandh = 36 + lh * len(lines); y0 = H - 56 - bandh
    def fn(ov, ox, oy): ov[:] = (22, 18, 15)
    ovl(fr, (0, y0, W, y0 + bandh), .74 * a, fn)
    cum = 0
    for i, (l, s) in enumerate(zip(lines, sprs)):
        f = clamp((prog - cum) / len(l)); cum += len(l)
        if f <= 0: break
        blit(fr, reveal(s, f), W / 2 - s.shape[1] / 2, y0 + 18 + lh * i + lh / 2, a, anchor='l')


# ---------------- scenes ----------------
SEAL_MING = seal('明', 150)
SEAL_MING_S = seal('明', 90, seed=5)


def s1(fr, t, T):
    title = tsprite('大明', SERIF_B, 300, INK, spacing=40)
    f = ezio((t - .4) / 1.5)
    if f > 0: blit(fr, reveal(title, f, 160), 960 - title.shape[1] / 2, 420, 1, anchor='l')
    if t > 1.9:
        k = ez((t - 1.9) / .22)
        blit(fr, SEAL_MING, 1395, 335, clamp((t - 1.9) / .08), scale=1 + .6 * (1 - k))
    a = ez((t - 2.5) / .8)
    blit(fr, tsprite('二百七十六年的兴与衰', SERIF, 64, INK, spacing=16), 960, 650 + 20 * (1 - a), a)
    a2 = ez((t - 3.1) / .8)
    blit(fr, tsprite('1368  —  1644', SANS_R, 40, DIM, spacing=4), 960, 748, a2)
    L = 170 * ez((t - 3.1) / 1.0)
    if L > 1:
        cv2.line(fr, (int(780 - L), 748), (780, 748), RED, 2, cv2.LINE_AA)
        cv2.line(fr, (1140, 748), (int(1140 + L), 748), RED, 2, cv2.LINE_AA)


def flag(fr, x, y, t, sc, ph):
    cv2.line(fr, (int(x), int(y)), (int(x), int(y - 78 * sc)), INK, max(2, int(3 * sc)), cv2.LINE_AA)
    top = y - 78 * sc
    up = [(x + u * 62 * sc, top + math.sin(u * 3 - t * 6 + ph) * 5 * u * sc) for u in np.linspace(0, 1, 12)]
    dn = [(px, py + 34 * sc) for px, py in up[::-1]]
    cv2.fillPoly(fr, [np.array(up + dn, np.int32)], RED, cv2.LINE_AA)


def s2(fr, t, T):
    a = ez((t - .2) / 1.0); sc = .98 + .06 * t / T
    yb = 880 + 50 * (1 - a)
    blit(fr, CITY_DAY, 960, yb, a, scale=sc, anchor='b')
    wt = yb - 170 * sc
    if a > .95:
        for i, dx in enumerate((-640, -470, -300, 300, 470, 640)): flag(fr, 960 + dx * sc, wt, t, sc, i)
    v = vtext('应天府', SERIF_B, 46, INK)
    av = ez((t - 2.0) / .8)
    blit(fr, v, 1560, 470, av)
    if av > 0: cv2.line(fr, (1525, 360), (1525, int(360 + 220 * av)), RED, 3, cv2.LINE_AA)
    blit(fr, S2SEAL, 360, 460, clamp((t - 2.6) / .08), scale=1 + .5 * (1 - ez((t - 2.6) / .2)))


S2SEAL = seal('洪武', 120, rot=-6, seed=9)


def make_map():
    def fn(d, S):
        P = lambda pts: [(x * S, y * S) for x, y in pts]
        g = mix(PAPER, DIM, .22) + (255,)
        for x in range(0, W + 1, 120): d.line(P([(x, 0), (x, H)]), fill=g, width=S)
        for y in range(0, H + 1, 120): d.line(P([(0, y), (W, y)]), fill=g, width=S)
        xs = np.arange(600, 1640, 6)
        wall = [(x, 240 + 28 * math.sin(x / 95) + 14 * math.sin(x / 37)) for x in xs]
        d.line(P(wall), fill=INK + (255,), width=6 * S, joint='curve')
        for i in range(0, len(wall), 6):
            x, y = wall[i]; d.rectangle(P([(x - 5, y - 13), (x + 5, y - 2)]), fill=INK + (255,))
        hy = catmull([(380, 540), (600, 470), (760, 380), (900, 330), (1000, 370), (1050, 470), (1150, 520), (1330, 500), (1520, 530)], 20)
        d.line(P([tuple(p) for p in hy]), fill=(170, 136, 70, 255), width=7 * S, joint='curve')
        cj = catmull([(360, 790), (560, 750), (780, 780), (980, 735), (1140, 730), (1300, 705), (1540, 690)], 20)
        d.line(P([tuple(p) for p in cj]), fill=(88, 112, 128, 255), width=8 * S, joint='curve')
    sp = ss_sprite(W, H, fn, base=INK)
    for txt, x, y in (('长城', 700, 300), ('黄河', 640, 430), ('长江', 560, 820)):
        s = tsprite(txt, SERIF, 32, DIM, spacing=6)
        h, w = s.shape[:2]; x0, y0 = int(x - w / 2), int(y - h / 2)
        reg = sp[y0:y0 + h, x0:x0 + w]; reg[...] = np.where(s[..., 3:4] > reg[..., 3:4], s, reg)
    return sp


MAP = make_map()
NJ, BJ = (1300, 705), (1180, 320)
ROUTE3 = bez(NJ, (930, 560), BJ)


def pop_city(fr, p, name, t0, t, right=True):
    k = ez((t - t0) / .35)
    if k <= 0: return
    cv2.circle(fr, p, int(16 * k), RED, -1, cv2.LINE_AA)
    cv2.circle(fr, p, int(26 * k), RED, 3, cv2.LINE_AA)
    r = (t - t0) / 1.2
    if 0 < r < 1:
        ovl(fr, (p[0] - 110, p[1] - 110, p[0] + 110, p[1] + 110), 1 - r,
            lambda ov, ox, oy: cv2.circle(ov, (p[0] - ox, p[1] - oy), int(26 + 70 * r), RED, 3, cv2.LINE_AA))
    blit(fr, tsprite(name, SERIF_B, 50, INK, spacing=4), p[0] + (44 if right else -44), p[1], k, anchor='l' if right else 'r')


def s3(fr, t, T):
    blit(fr, MAP, 0, 0, ez(t / .8), anchor='tl')
    pop_city(fr, NJ, '南京', .6, t)
    p = ezio((t - 1.4) / 2.4)
    if p > 0:
        head, dv = dashed(fr, ROUTE3, p, RED, 6)
        ang = math.atan2(dv[1], dv[0]); hx, hy = head
        tri = np.array([(hx + 22 * math.cos(ang), hy + 22 * math.sin(ang)),
                        (hx + 14 * math.cos(ang + 2.4), hy + 14 * math.sin(ang + 2.4)),
                        (hx + 14 * math.cos(ang - 2.4), hy + 14 * math.sin(ang - 2.4))], np.int32)
        if p < .99: cv2.fillPoly(fr, [tri], RED, cv2.LINE_AA)
    blit(fr, tsprite('靖难之役  1399—1402', SANS, 34, RED), 760, 560, ez((t - 2.1) / .6))
    pop_city(fr, BJ, '北京', 3.9, t)
    blit(fr, tsprite('1421 年迁都', SANS, 34, RED), 1224, 376, ez((t - 4.4) / .6), anchor='l')


def s4(fr, t, T):
    for i in range(36):
        r, c = divmod(i, 9)
        k = ez((t - .4 - i * .045) / .35)
        if k <= 0: continue
        x = 190 + c * 94 + 40; y = 300 + r * 128 + 56
        blit(fr, BOOKS[(i * 7) % 3], x, y + 18 * (1 - k), k, scale=.85 + .15 * k)
    a = ez((t - .8) / .6)
    blit(fr, tsprite('《永乐大典》', SERIF_B, 72, RED), 1450, 330, a)
    v = int(round(22877 * ez((t - 1.1) / 2.6)))
    if t > 1.1:
        cs = tsprite(f'{v:,}', SERIF_B, 150, INK)
        blit(fr, cs, 1575, 488, a, anchor='r')
        blit(fr, tsprite('卷', SERIF_B, 60, INK), 1585, 520, a, anchor='l')
    blit(fr, tsprite('约 3.7 亿字  ·  1408 年编成', SANS_R, 38, DIM), 1450, 628, ez((t - 2.4) / .7))


STOPS = [((1650, 190), '刘家港', 'r'), ((1520, 430), '占城', 'r'), ((1300, 600), '满剌加', 'r'),
         ((950, 640), '锡兰', 'b'), ((820, 480), '古里', 'l'), ((560, 250), '忽鲁谟斯', 'r'), ((330, 520), '东非', 'b')]
NSEG = 50
ROUTE5 = catmull([s[0] for s in STOPS], NSEG)


def make_sea():
    def fn(d, S):
        g = mix(PAPER, DIM, .2) + (255,)
        for cx, cy, ax, ay in ((1560, 300, 240, 190), (840, 360, 120, 190), (958, 585, 24, 34), (420, 190, 200, 110), (200, 700, 210, 330), (1340, 500, 40, 110)):
            d.ellipse((S * (cx - ax), S * (cy - ay), S * (cx + ax), S * (cy + ay)), fill=g)
        g2 = mix(PAPER, DIM, .14) + (255,)
        for x in range(0, W + 1, 120): d.line(((x * S, 0), (x * S, H * S)), fill=g2, width=S)
        for y in range(0, H + 1, 120): d.line(((0, y * S), (W * S, y * S)), fill=g2, width=S)
    return ss_sprite(W, H, fn, base=DIM)


SEA = make_sea()
_rng = np.random.default_rng(4)
WAVES = []
while len(WAVES) < 70:
    x, y = _rng.uniform(60, 1860), _rng.uniform(260, 840)
    land = SEA[int(y), int(x), 3] > 20 and not (abs(x % 120) < 2 or abs(y % 120) < 2)
    if SEA[int(y), int(x)][:3].mean() < 200 and SEA[int(y), int(x), 3] > 200: continue
    WAVES.append((x, y, _rng.uniform(0, 6)))
WAVEC = mix(PAPER, DIM, .55)


def s5(fr, t, T):
    a = ez(t / .8)
    blit(fr, SEA, 0, 0, a, anchor='tl')
    for x, y, ph in WAVES:
        xx = x + 8 * math.sin(t * .9 + ph)
        pts = np.array([(xx + u, y + 5 * math.sin(u / 6 + t * 2 + ph)) for u in range(0, 40, 4)], np.int32)
        cv2.polylines(fr, [pts], False, WAVEC, 2, cv2.LINE_AA)
    p = ezio((t - .7) / (T - 2.4))
    head, dv = dashed(fr, ROUTE5, max(p, .001), RED, 5)
    n_pass = p * (len(ROUTE5) - 1)
    for i, (pt, name, side) in enumerate(STOPS):
        t_hit = i * NSEG
        if n_pass + .5 < t_hit and i > 0: continue
        cv2.circle(fr, pt, 11, RED, -1, cv2.LINE_AA); cv2.circle(fr, pt, 19, RED, 2, cv2.LINE_AA)
        s = tsprite(name, SERIF_B, 38, INK)
        off = {'r': (32, 0, 'l'), 'l': (-32, 0, 'r'), 'b': (0, 46, 'c'), 't': (0, -46, 'c')}[side]
        blit(fr, s, pt[0] + off[0], pt[1] + off[1], 1, anchor=off[2])
    bob = 5 * math.sin(t * 3)
    blit(fr, SHIP, head[0], head[1] - 8 + bob, a, scale=.72, anchor='b')
    ai = ez((t - 1.2) / .7)
    blit(fr, tsprite('七下西洋', SERIF_B, 72, INK, spacing=6), 110, 735, ai, anchor='l')
    blit(fr, tsprite('船队约 2.7 万人  ·  宝船六十余艘', SANS_R, 32, DIM), 112, 805, ez((t - 1.6) / .7), anchor='l')


def s6(fr, t, T, d):
    q = ez((t - 1.15) / 1.8)
    draw_cracks(fr, CR6, q, mix((40, 32, 28), (196, 72, 60), d), 3)
    if t > 1.0:
        k = ez((t - 1.0) / .22)
        sh = 12 * math.sin(t * 70) * math.exp(-max(0, t - 1.2) * 6) if t > 1.15 else 0
        blit(fr, tsprite('土木堡', SERIF_B, 220, LIGHT, spacing=24), 960 + sh, 430, clamp((t - 1.0) / .12), scale=1 + .25 * (1 - k))
    blit(fr, tsprite('1449', SANS, 48, (214, 98, 80), spacing=14), 960, 620, ez((t - 1.9) / .6))
    blit(fr, tsprite('明英宗被俘  ·  明军精锐尽失', SANS_R, 34, (196, 184, 160)), 960, 690, ez((t - 2.4) / .6))


CARDS = [card(s, 300, 170, (224, 210, 180), INK, 3, INK, 64) for s in ('田赋', '徭役', '杂税')]
BIGCARD = card('一条鞭法', 580, 210, (238, 222, 184), GOLD, 7, RED, 100)


def s7(fr, t, T):
    m = ezio((t - 2.6) / 1.1)
    for i, cs in enumerate(CARDS):
        k = ez((t - .4 - i * .25) / .5)
        x0 = 560 + i * 400; x = x0 + (960 - x0) * m
        al = k * (1 - ez((t - 3.4) / .35))
        blit(fr, cs, x, 470 + 20 * (1 - k), al)
    if t > 3.4:
        k = ez((t - 3.4) / .45)
        blit(fr, BIGCARD, 960, 470, k, scale=.8 + .2 * k)
    blit(fr, tsprite('合并赋役  ·  折银缴纳', SANS, 40, INK, spacing=4), 960, 640, ez((t - 4.1) / .6))
    ab = ez((t - 4.7) / .5)
    if ab > 0:
        frac = .22 + .68 * ezio((t - 5.0) / 2.4)
        def fn(ov, ox, oy):
            cv2.rectangle(ov, (660 - ox, 724 - oy), (1320 - ox, 756 - oy), (212, 198, 168), -1, cv2.LINE_AA)
            cv2.rectangle(ov, (660 - ox, 724 - oy), (int(660 + 660 * frac) - ox, 756 - oy), GOLD, -1, cv2.LINE_AA)
            cv2.rectangle(ov, (660 - ox, 724 - oy), (1320 - ox, 756 - oy), INK, 2, cv2.LINE_AA)
        ovl(fr, (640, 710, 1340, 770), ab, fn)
        blit(fr, tsprite('国库', SERIF_B, 40, INK), 636, 740, ab, anchor='r')
        blit(fr, tsprite('充盈', SERIF_B, 36, GOLD), 1340, 740, ab * ez((t - 6.8) / .5), anchor='l')


STAMPS = [(seal('怠政', 170, rot=-7, seed=21), '万历帝多年不上朝', (470, 400)),
          (seal('党争', 170, rot=5, seed=22), '朝中派系倾轧不休', (1090, 400)),
          (seal('外患', 170, rot=6, seed=23), '1619 年萨尔浒惨败', (470, 690)),
          (seal('天灾', 170, rot=-4, seed=24), '小冰期旱灾与饥荒', (1090, 690))]


def s8(fr, t, T, d):
    draw_cracks(fr, CR8, ez((t - .5) / (T - 1.5)), mix(mix(PAPER, (150, 60, 50), .45), (120, 50, 40), d), 2)
    for i, (sp, desc, (x, y)) in enumerate(STAMPS):
        t0 = 1.0 + i * 1.15
        if t < t0: continue
        k = ez((t - t0) / .2)
        blit(fr, sp, x, y, clamp((t - t0) / .07), scale=1 + .5 * (1 - k))
        blit(fr, tsprite(desc, SANS, 36, INK), x + 120, y, ez((t - t0 - .3) / .5), anchor='l')


_r9 = np.random.default_rng(12)
EMBERS = [(_r9.uniform(150, 1770), _r9.uniform(40, 120), _r9.uniform(0, 900), _r9.uniform(1.5, 4.2), _r9.uniform(0, 6)) for _ in range(90)]


def s9(fr, t, T, d):
    sy = 560 + 120 * ezio(t / T)
    ovl(fr, (960 - 200, int(sy) - 200, 960 + 200, int(sy) + 200), ez((t - .3) / 1.0),
        lambda ov, ox, oy: cv2.circle(ov, (960 - ox, int(sy) - oy), 190, (176, 48, 38), -1, cv2.LINE_AA))
    for k, (yy, x0, x1) in enumerate(((520, 700, 1100), (590, 860, 1260), (650, 640, 980))):
        xs = 30 * math.sin(t * .4 + k)
        cv2.line(fr, (int(x0 + xs), yy), (int(x1 + xs), yy), (26, 21, 18), 6, cv2.LINE_AA)
    blit(fr, CITY_NIGHT, 960, H + 10, 1, anchor='b')
    for i, (x0, sp, ph, r, w) in enumerate(EMBERS):
        y = 1010 - ((t * sp + ph) % 760)
        x = x0 + 22 * math.sin(t * 1.3 + w)
        fl = .45 + .55 * (.5 + .5 * math.sin(t * 5 + w * 3))
        cv2.circle(fr, (int(x), int(y)), int(r), mix((40, 30, 24), (236, 150, 70), fl * d), -1, cv2.LINE_AA)
    blit(fr, tsprite('1644', SERIF_B, 170, LIGHT, spacing=18), 960, 300, ez((t - 1.0) / .9))


MILES = [(1368, '明朝建立', GOLD), (1405, '郑和下西洋', GOLD), (1421, '迁都北京', GOLD), (1449, '土木堡之变', RED),
         (1581, '一条鞭法', GOLD), (1619, '萨尔浒之战', RED), (1644, '明朝灭亡', RED)]
MX0, MX1, MY = 190, 1730, 520


def s10(fr, t, T):
    blit(fr, tsprite('大明  1368 — 1644', SERIF_B, 64, INK, spacing=6), 960, 225, ez((t - .2) / .8))
    p = ezio((t - .4) / 1.5)
    if p > 0: cv2.line(fr, (MX0, MY), (int(MX0 + (MX1 - MX0) * p), MY), INK, 4, cv2.LINE_AA)
    for i, (y, ev, col) in enumerate(MILES):
        k = ez((t - 1.5 - i * .5) / .4)
        if k <= 0: continue
        x = int(MX0 + (y - 1368) / 276 * (MX1 - MX0)); up = i % 2 == 0; sgn = -1 if up else 1
        cv2.line(fr, (x, MY), (x, int(MY + sgn * 52 * k)), col, 3, cv2.LINE_AA)
        cv2.circle(fr, (x, MY), int(13 * k), col, -1, cv2.LINE_AA); cv2.circle(fr, (x, MY), int(5 * k), PAPER, -1, cv2.LINE_AA)
        blit(fr, tsprite(str(y), SANS, 36, col), x, MY + sgn * 82, k)
        blit(fr, tsprite(ev, SERIF_B, 36, INK), x, MY + sgn * 128, k)
    k = ez((t - 5.4) / .25)
    if t > 5.4: blit(fr, SEAL_MING_S, 1700, 225, clamp((t - 5.4) / .06), scale=1 + .5 * (1 - k))


# (name, dur, chapter, era, year(t)->, caption, fn, dark(t)->)
def lin(a, b, t0, t1): return lambda t, T: a + (b - a) * ezio((t - t0) / (t1 - t0))
def dark_in_out(t, T): return ez(t / .9) * (1 - ezio((t - (T - .9)) / .9))

SCENES = [
    ('s01', 7.0, None, None, None, '', s1, None),
    ('s02', 9.0, '第一章  开国', '洪武元年 · 1368', lin(1368, 1368, 0, 1), '1368 年，朱元璋在应天府称帝，\n国号大明，年号洪武。', s2, None),
    ('s03', 9.0, '第二章  迁都', '永乐十九年 · 1421', lin(1368, 1421, .2, 4.5), '燕王朱棣起兵“靖难”，1402 年夺得皇位；\n1421 年，明朝正式迁都北京。', s3, None),
    ('s04', 8.0, '第三章  盛世', '永乐六年 · 1408', lin(1421, 1408, 0, 1.2), '1408 年，《永乐大典》编成，共 22877 卷，\n是中国古代规模最大的类书。', s4, None),
    ('s05', 9.0, '第四章  远航', '永乐三年 — 宣德八年 · 1405–1433', lin(1405, 1433, .7, 6.6), '1405 至 1433 年，郑和率船队七下西洋，\n最远抵达东非沿岸。', s5, None),
    ('s06', 7.5, '第五章  转折', '正统十四年 · 1449', lin(1433, 1449, 0, 1.2), '1449 年，明英宗亲征瓦剌，在土木堡兵败被俘，\n明朝从此由攻转守。', s6, dark_in_out),
    ('s07', 9.0, '第六章  中兴', '万历九年 · 1581', lin(1449, 1581, 0, 1.4), '万历初年，首辅张居正推行改革，\n以一条鞭法合并赋役、折银征收，国库一度充盈。', s7, None),
    ('s08', 9.5, '第七章  积弊', '万历 — 崇祯 · 1582–1644', lin(1582, 1640, .5, 8.5), '此后皇帝长年怠政，朝中党争不断；1619 年萨尔浒惨败，\n北方又连年大旱，饥民四起。', s8, lambda t, T: .18 * ez(t / 2) * (1 - ezio((t - (T - .8)) / .8))),
    ('s09', 9.0, '第八章  终章', '崇祯十七年 · 1644', lin(1640, 1644, 0, 1), '1644 年，李自成攻破北京，崇祯帝自缢于煤山；\n同年清军入关，明朝的统治走向终结。', s9, dark_in_out),
    ('s10', 9.0, None, None, None, '二百七十六年间，大明从开拓走向守成，\n最终亡于内忧外患。', s10, None),
]


def frame(si, t):
    name, T, chap, era, yfn, cap, fn, dfn = SCENES[si]
    d = dfn(t, T) if dfn else 0.
    base = base_bg(d); fr = base.copy()
    if fn in (s6, s8, s9): fn(fr, t, T, d)
    else: fn(fr, t, T)
    if chap:
        ha = ez((t - .2) / .6)
        hud(fr, chap, era, yfn(t, T), ha, d)
    caption(fr, cap, t, T)
    k = min(ez(t / .5), 1 - ezio((t - (T - .5)) / .5))
    if si == 0: k = min(ez(t / 1.0), 1 - ezio((t - (T - .5)) / .5)); base = base * 0 if t < 1.0 else base
    if si == len(SCENES) - 1:
        k = min(ez(t / .5), 1.)
        e = ezio((t - (T - 1.2)) / 1.2)
        if e > 0: fr = cv2.addWeighted(fr, 1 - e, np.zeros_like(fr), e, 0)
    if k < .999: fr = cv2.addWeighted(fr, k, base, 1 - k, 0)
    return fr


def render(si):
    name, T = SCENES[si][0], SCENES[si][1]
    n = int(round(T * FPS)); tmp = f'{OUT}/{name}.tmp.mp4'
    p = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                          '-c:v', 'libx264', '-crf', '19', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', '-r', str(FPS), tmp], stdin=subprocess.PIPE)
    for i in range(n): p.stdin.write(frame(si, i / FPS).tobytes())
    p.stdin.close()
    if p.wait() == 0: os.replace(tmp, f'{OUT}/{name}.mp4')
    else: print('FAIL', name)


if __name__ == '__main__':
    if sys.argv[1] == 'still':
        si, t = int(sys.argv[2]), float(sys.argv[3])
        Image.fromarray(frame(si, t)).save(f'{OUT}/still_{si}_{t}.jpg', quality=88)
    elif sys.argv[1] == 'render':
        for s in sys.argv[2:]: render(int(s))
