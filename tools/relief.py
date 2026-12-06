"""地形晕渲：把 Natural Earth 1:1000 万晕渲图（SR_HR，公有领域）裁到亚洲，
重投影到清朝地图用的兰伯特等角圆锥投影，存成灰度 WebP。

输出 qing/img/relief.webp 和 data/relief_qing.json（图片四角对应的投影坐标）。
灰度以 128 为“平地”：比 128 暗是背光坡，亮是向光坡，网页里用 soft-light 叠加。

    python tools/relief.py                    # 下载并处理（GitHub Actions 上运行）
    python tools/relief.py --test 源图.png    # 本地验证几何：用任意等经纬度图代替晕渲图
    python tools/relief.py --equirect         # 明朝页面用：等经纬度，只裁剪不重投影 → web/img/relief.webp、data/relief_ming.json
"""
import io
import json
import math
import sys
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
URLS = ["https://naciscdn.org/naturalearth/10m/raster/SR_HR.zip",
        "https://www.naturalearthdata.com/http//www.naturalearthdata.com/download/10m/raster/SR_HR.zip"]
LON0, LON1, LAT0, LAT1 = 50.0, 175.0, -8.0, 70.0   # 裁剪范围（经纬度）
OUT_W = 3600                                         # 输出宽度（像素）

# 与网页模板 PJ 完全相同的投影：兰伯特等角圆锥，标准纬线 25°、47°，原点 36°N、105°E，单位为“度”
_r = math.pi / 180
_f1, _f2, _f0, _l0 = 25 * _r, 47 * _r, 36 * _r, 105 * _r
_t = lambda f: np.tan(np.pi / 4 + f / 2)
_n = math.log(math.cos(_f1) / math.cos(_f2)) / math.log(_t(_f2) / _t(_f1))
_F = math.cos(_f1) * _t(_f1) ** _n / _n
_r0 = _F / _t(_f0) ** _n
_R = 180 / math.pi


def pj(lon, lat):
    p = _F / _t(np.asarray(lat) * _r) ** _n; th = _n * (np.asarray(lon) * _r - _l0)
    return _R * p * np.sin(th), _R * (_r0 - p * np.cos(th))


def pji(X, Y):
    x = X / _R; y = _r0 - Y / _R; p = np.sign(_n) * np.hypot(x, y); th = np.arctan2(x, y)
    return (_l0 + th / _n) / _r, (2 * np.arctan((_F / p) ** (1 / _n)) - np.pi / 2) / _r


def warp(src, lon0, lon1, lat0, lat1, out_w=OUT_W):
    """src：等经纬度灰度数组，覆盖 [lon0,lon1]×[lat0,lat1]（第 0 行是北边）。返回投影后的数组和四角投影坐标。"""
    h, w = src.shape
    bl = np.linspace(lon0, lon1, 200); bt = np.linspace(lat0, lat1, 200)
    edge = [(bl, np.full_like(bl, lat0)), (bl, np.full_like(bl, lat1)), (np.full_like(bt, lon0), bt), (np.full_like(bt, lon1), bt)]
    xs = np.concatenate([pj(a, b)[0] for a, b in edge]); ys = np.concatenate([pj(a, b)[1] for a, b in edge])
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    out_h = int(round(out_w * (y1 - y0) / (x1 - x0)))
    X, Y = np.meshgrid(np.linspace(x0, x1, out_w), np.linspace(y1, y0, out_h))   # 第 0 行是北边（Y 最大）
    lon, lat = pji(X, Y)
    fx = (lon - lon0) / (lon1 - lon0) * (w - 1); fy = (lat1 - lat) / (lat1 - lat0) * (h - 1)
    inside = (fx >= 0) & (fx <= w - 1) & (fy >= 0) & (fy <= h - 1)
    fx = np.clip(fx, 0, w - 1.001); fy = np.clip(fy, 0, h - 1.001)
    ix, iy = fx.astype(np.int32), fy.astype(np.int32); dx, dy = fx - ix, fy - iy
    s = src.astype(np.float32)
    v = (s[iy, ix] * (1 - dx) * (1 - dy) + s[iy, ix + 1] * dx * (1 - dy) + s[iy + 1, ix] * (1 - dx) * dy + s[iy + 1, ix + 1] * dx * dy)
    return v, inside, dict(x0=float(x0), y0=float(y0), x1=float(x1), y1=float(y1), w=out_w, h=out_h)


def to_softlight(v, inside):
    """把晕渲灰度换成以 128 为平地的叠加图：取最常见的灰度当平地，背光坡压暗、向光坡提亮。"""
    vals = v[inside].astype(np.int32)
    flat = np.bincount(np.clip(vals, 0, 255), minlength=256).argmax()
    lo = np.percentile(vals, 1)
    gain = 110 / max(8, flat - lo)
    out = 128 + (v - flat) * gain
    out[~inside] = 128
    return np.clip(out, 0, 255).astype(np.uint8), int(flat)


def download():
    import urllib.request
    for u in URLS:
        try:
            print("下载", u)
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "ming-atlas/1.0"}), timeout=300) as r:
                return r.read()
        except Exception as e:
            print("失败", e)
    raise RuntimeError("晕渲图下载失败")


def main():
    Image.MAX_IMAGE_PIXELS = None
    out_img = ROOT / "qing" / "img" / "relief.webp"; out_meta = ROOT / "data" / "relief_qing.json"
    if "--test" in sys.argv:
        src = np.asarray(Image.open(sys.argv[sys.argv.index("--test") + 1]).convert("L"))
        v, inside, meta = warp(src, LON0, LON1, LAT0, LAT1, out_w=1800)
        Image.fromarray(np.clip(v, 0, 255).astype(np.uint8)).save("/tmp/relief_test.webp", quality=80)
        json.dump(meta, open("/tmp/relief_test.json", "w")); print("测试输出 /tmp/relief_test.webp", meta); return
    if out_img.exists() and out_meta.exists() and "--force" not in sys.argv:
        print("地形晕渲已存在，跳过"); return
    z = zipfile.ZipFile(io.BytesIO(download()))
    name = next(n for n in z.namelist() if n.lower().endswith((".tif", ".tiff")))
    im = Image.open(io.BytesIO(z.read(name))).convert("L"); W, H = im.size   # 全球 21600×10800，每度 60 像素
    print("原图", name, im.size)
    box = (int((LON0 + 180) / 360 * W), int((90 - LAT1) / 180 * H), int((LON1 + 180) / 360 * W), int((90 - LAT0) / 180 * H))
    src = np.asarray(im.crop(box)); del im
    lon0 = box[0] / W * 360 - 180; lon1 = box[2] / W * 360 - 180; lat1 = 90 - box[1] / H * 180; lat0 = 90 - box[3] / H * 180
    v, inside, meta = warp(src, lon0, lon1, lat0, lat1)
    out, flat = to_softlight(v, inside)
    out_img.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(out).save(out_img, quality=72, method=6)
    meta.update(source="Natural Earth 1:10m Shaded Relief (SR_HR), public domain", flat=flat)
    out_meta.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("地形晕渲", out_img, meta, round(out_img.stat().st_size / 1024), "KB")


# ---------- 明朝页面：等经纬度（只裁剪、缩放，不重投影） ----------
# 明朝地图 X = (lon - C.lon) * KX * zoom + W/2、Y = (C.lat - lat) * zoom + H/2（KX = cos 32°），
# 所以图片只要记下经纬度范围，网页里按 X([lon0, lat1])、Yp([lon0, lat1]) 直接 drawImage。
M_LON0, M_LON1, M_LAT0, M_LAT1 = 30.0, 160.0, -12.0, 62.0   # 覆盖郑和航线（东非）到东北亚
M_OUT_W = 3600
M_KX = math.cos(32 * math.pi / 180)


def main_equirect():
    Image.MAX_IMAGE_PIXELS = None
    out_img = ROOT / "web" / "img" / "relief.webp"; out_meta = ROOT / "data" / "relief_ming.json"
    if out_img.exists() and out_meta.exists() and "--force" not in sys.argv:
        print("明朝地形晕渲已存在，跳过"); return
    z = zipfile.ZipFile(io.BytesIO(download()))
    name = next(n for n in z.namelist() if n.lower().endswith((".tif", ".tiff")))
    im = Image.open(io.BytesIO(z.read(name))).convert("L"); W, H = im.size
    box = (int((M_LON0 + 180) / 360 * W), int((90 - M_LAT1) / 180 * H), int((M_LON1 + 180) / 360 * W), int((90 - M_LAT0) / 180 * H))
    lon0 = box[0] / W * 360 - 180; lon1 = box[2] / W * 360 - 180; lat1 = 90 - box[1] / H * 180; lat0 = 90 - box[3] / H * 180
    crop = im.crop(box); del im
    # 屏幕上纬度 1° 比经度 1° 长 1/KX 倍，竖向多给些像素，让像素在屏幕上接近正方形
    out_h = int(round(M_OUT_W * (lat1 - lat0) / ((lon1 - lon0) * M_KX)))
    v = np.asarray(crop.resize((M_OUT_W, out_h), Image.LANCZOS)).astype(np.float32); del crop
    inside = np.ones(v.shape, dtype=bool)
    out, flat = to_softlight(v, inside)
    out_img.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(out).save(out_img, quality=72, method=6)
    meta = dict(lon0=lon0, lon1=lon1, lat0=lat0, lat1=lat1, w=M_OUT_W, h=out_h, flat=flat,
                source="Natural Earth 1:10m Shaded Relief (SR_HR), public domain")
    out_meta.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("明朝地形晕渲", out_img, meta, round(out_img.stat().st_size / 1024), "KB")


if __name__ == "__main__":
    main_equirect() if "--equirect" in sys.argv else main()
