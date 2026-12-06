"""在 GitHub Actions 上下载外部素材（本地网络受限时用）。

1. Natural Earth 1:5000 万陆地轮廓（公有领域），裁剪到亚洲—印度洋范围并简化 → data/ne_land.json
2. 明代皇帝画像：取各皇帝英文维基条目的主图，只保留维基共享资源标注为公有领域的，
   缩成 320 像素宽 → web/img/emperors/<年号>.jpg，来源和许可写进 data/portraits.json
"""
import io
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UA = {"User-Agent": "ming-atlas/1.0 (https://github.com/bluesky-rgb/ming-atlas)"}


def get(url):
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read()
        except Exception as e:
            print("retry", url, e); time.sleep(3 * (i + 1))
    raise RuntimeError(url)


def land():
    from shapely.geometry import shape, box, mapping
    from shapely.ops import unary_union
    src = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_land.geojson"
    gj = json.loads(get(src))
    clip = box(25, -15, 160, 62)
    geoms = []
    for f in gj["features"]:
        g = shape(f["geometry"]).intersection(clip)
        if not g.is_empty:
            geoms.append(g)
    g = unary_union(geoms).simplify(0.04, preserve_topology=True)
    polys = [g] if g.geom_type == "Polygon" else list(g.geoms)
    rings = []
    for p in polys:
        if p.area < 0.02:  # 去掉极小的岛
            continue
        rings.append([[round(x, 2), round(y, 2)] for x, y in p.exterior.coords])
    out = ROOT / "data" / "ne_land.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"source": "Natural Earth 1:50m land (public domain), " + src, "rings": rings}, separators=(",", ":")))
    print("land rings", len(rings), "points", sum(len(r) for r in rings), out.stat().st_size // 1024, "KB")


EMPERORS = [
    ("洪武", "Hongwu Emperor"), ("建文", "Jianwen Emperor"), ("永乐", "Yongle Emperor"),
    ("洪熙", "Hongxi Emperor"), ("宣德", "Xuande Emperor"), ("正统", "Emperor Yingzong of Ming"),
    ("景泰", "Jingtai Emperor"), ("成化", "Chenghua Emperor"), ("弘治", "Hongzhi Emperor"),
    ("正德", "Zhengde Emperor"), ("嘉靖", "Jiajing Emperor"), ("隆庆", "Longqing Emperor"),
    ("万历", "Wanli Emperor"), ("泰昌", "Taichang Emperor"), ("天启", "Tianqi Emperor"),
    ("崇祯", "Chongzhen Emperor"),
]


def portraits():
    from PIL import Image
    outdir = ROOT / "web" / "img" / "emperors"
    outdir.mkdir(parents=True, exist_ok=True)
    credits = {}
    for nh, title in EMPERORS:
        q = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
            {"action": "query", "format": "json", "redirects": 1, "prop": "pageimages", "piprop": "name", "titles": title})
        pages = json.loads(get(q))["query"]["pages"]
        name = next(iter(pages.values())).get("pageimage")
        if not name:
            print(nh, "无主图"); continue
        q = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(
            {"action": "query", "format": "json", "prop": "imageinfo", "titles": "File:" + name,
             "iiprop": "url|extmetadata", "iiurlwidth": 640})
        pages = json.loads(get(q))["query"]["pages"]
        info = next(iter(pages.values())).get("imageinfo")
        if not info:
            print(nh, name, "不在共享资源"); continue
        info = info[0]; meta = info.get("extmetadata", {})
        lic = meta.get("LicenseShortName", {}).get("value", "")
        if "public domain" not in lic.lower() and lic.upper() not in ("PD", "CC0"):
            print(nh, name, "许可不是公有领域：", lic); continue
        im = Image.open(io.BytesIO(get(info["thumburl"]))).convert("RGB")
        w = 320; im = im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
        im.save(outdir / f"{nh}.jpg", quality=84, optimize=True)
        credits[nh] = {"file": name, "page": info["descriptionurl"], "license": lic,
                       "credit": meta.get("Credit", {}).get("value", "")[:200]}
        print(nh, name, lic, im.size)
        time.sleep(1)
    (ROOT / "data" / "portraits.json").write_text(json.dumps(credits, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    land()
    portraits()
