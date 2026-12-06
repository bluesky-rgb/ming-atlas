"""在 GitHub Actions 上下载外部素材（本地网络受限时用）。

1. Natural Earth 1:5000 万陆地轮廓（公有领域），裁剪到亚洲—印度洋范围并简化 → data/ne_land.json
2. 明代皇帝画像：取各皇帝英文维基条目的主图，只保留维基共享资源标注为公有领域的，
   缩成 320 像素宽 → web/img/emperors/<年号>.jpg，来源和许可写进 data/portraits.json
3. 清代人物画像：同样的规则 → qing/img/full/<键>.jpg（皇帝用年号作键，其他人用中文名），
   再按 QING_CROP 裁出头像 qing/img/faces/<键>_face.jpg，来源和许可写进 data/portraits_qing.json。
   已下载过的不再重复下载；只改 QING_CROP 时会用已有原图重新裁剪。
"""
import io
import json
import re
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


def wiki_image(key, title, lang="en", allow_cc=False):
    """维基条目主图 → (图片字节, 来源信息)。默认只要公有领域；allow_cc 时也接受署名类知识共享许可（网页上注明作者与许可）。"""
    q = f"https://{lang}.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
        {"action": "query", "format": "json", "redirects": 1, "prop": "pageimages", "piprop": "name", "titles": title})
    pages = json.loads(get(q))["query"]["pages"]
    name = next(iter(pages.values())).get("pageimage")
    if not name:
        print(key, "无主图"); return None
    q = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(
        {"action": "query", "format": "json", "prop": "imageinfo", "titles": "File:" + name,
         "iiprop": "url|extmetadata", "iiurlwidth": 640})
    pages = json.loads(get(q))["query"]["pages"]
    info = next(iter(pages.values())).get("imageinfo")
    if not info:
        print(key, name, "不在共享资源"); return None
    info = info[0]; meta = info.get("extmetadata", {})
    lic = meta.get("LicenseShortName", {}).get("value", "")
    pd = "public domain" in lic.lower() or lic.upper() in ("PD", "CC0")
    cc = allow_cc and re.match(r"CC[ -]BY(-SA)?[ -]\d", lic.upper().replace("CC-BY", "CC BY"))
    if not (pd or cc):
        print(key, name, "许可不可用：", lic); return None
    artist = re.sub(r"<[^>]+>", "", meta.get("Artist", {}).get("value", "")).strip()[:80]
    return get(info["thumburl"]), {"file": name, "page": info["descriptionurl"], "license": lic, "pd": bool(pd),
                                   "artist": artist, "licenseUrl": meta.get("LicenseUrl", {}).get("value", ""),
                                   "credit": meta.get("Credit", {}).get("value", "")[:200]}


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


QING = [
    ("天命", "Nurhaci"), ("天聪", "Hong Taiji"), ("顺治", "Shunzhi Emperor"), ("康熙", "Kangxi Emperor"),
    ("雍正", "Yongzheng Emperor"), ("乾隆", "Qianlong Emperor"), ("嘉庆", "Jiaqing Emperor"),
    ("道光", "Daoguang Emperor"), ("咸丰", "Xianfeng Emperor"), ("同治", "Tongzhi Emperor"),
    ("光绪", "Guangxu Emperor"), ("宣统", "Puyi"),
    ("郑成功", "Koxinga"), ("施琅", "Shi Lang"), ("吴三桂", "Wu Sangui"), ("史可法", "Shi Kefa"),
    ("多尔衮", "Dorgon"), ("李定国", "Li Dingguo"), ("噶尔丹", "Galdan Boshugtu Khan"), ("索额图", "Songgotu"),
    ("鄂尔泰", "Ortai"), ("兆惠", "Zhaohui"), ("福康安", "Fuk'anggan"), ("纪昀", "Ji Yun"),
    ("马戛尔尼", "George Macartney, 1st Earl Macartney"), ("和珅", "Heshen"), ("林则徐", "Lin Zexu"),
    ("魏源", "Wei Yuan"), ("洪秀全", "Hong Xiuquan"), ("曾国藩", "Zeng Guofan"), ("李鸿章", "Li Hongzhang"),
    ("石达开", "Shi Dakai"), ("慈禧太后", "Empress Dowager Cixi"), ("左宗棠", "Zuo Zongtang"),
    ("丁汝昌", "Ding Ruchang"), ("阿古柏", "Yaqub Beg"), ("曾纪泽", "Zeng Jize"), ("冯子材", "Feng Zicai"),
    ("刘铭传", "Liu Mingchuan"), ("邓世昌", "Deng Shichang"), ("康有为", "Kang Youwei"),
    ("梁启超", "Liang Qichao"), ("奕劻", "Yikuang, Prince Qing"), ("荣赫鹏", "Francis Younghusband"),
    ("张之洞", "Zhang Zhidong"), ("黄兴", "Huang Xing"), ("黎元洪", "Li Yuanhong"),
    ("袁世凯", "Yuan Shikai"), ("孙中山", "Sun Yat-sen"),
]
# 头像裁剪：(中心 x, 中心 y, 边长)，都是原图宽度的比例。看过下载的原图后逐个校准。
QING_CROP = {
    "天命": (.5, .25, .26), "天聪": (.5, .24, .26), "顺治": (.5, .31, .24), "康熙": (.5, .3, .24),
    "雍正": (.5, .3, .24), "乾隆": (.5, .355, .15), "嘉庆": (.5, .3, .24), "道光": (.5, .29, .24),
    "咸丰": (.5, .31, .24), "同治": (.5, .31, .24), "光绪": (.5, .43, .15), "宣统": (.48, .23, .3),
    "郑成功": (.5, .3, .3), "施琅": (.52, .47, .38), "吴三桂": (.5, .21, .26), "史可法": (.48, .28, .3),
    "多尔衮": (.48, .37, .18), "鄂尔泰": (.48, .37, .17), "兆惠": (.31, .29, .15), "福康安": (.5, .28, .24),
    "纪昀": (.5, .2, .34), "马戛尔尼": (.62, .38, .45), "和珅": (.5, .32, .3), "林则徐": (.5, .4, .4),
    "魏源": (.5, .27, .26), "洪秀全": (.58, .4, .44), "曾国藩": (.5, .55, .48), "李鸿章": (.5, .33, .38),
    "慈禧太后": (.45, .4, .24), "左宗棠": (.48, .39, .22), "丁汝昌": (.45, .55, .7), "阿古柏": (.5, .31, .4),
    "曾纪泽": (.43, .21, .26), "冯子材": (.45, .2, .28), "刘铭传": (.5, .55, .62), "邓世昌": (.47, .62, .62),
    "康有为": (.45, .32, .32), "梁启超": (.52, .38, .4), "奕劻": (.5, .3, .2), "荣赫鹏": (.45, .5, .5),
    "石达开": (.53, .14, .2), "张之洞": (.5, .22, .34), "黄兴": (.47, .29, .24), "黎元洪": (.5, .32, .4), "袁世凯": (.5, .44, .4), "孙中山": (.5, .5, .68),
}


def qing_crop(im, key):
    w, h = im.size
    if key in QING_CROP:
        cx, cy, s = QING_CROP[key]
    elif h / w > 1.55:   # 竖长的全身朝服像：脸小、在上部
        cx, cy, s = .5, .2, .34
    elif h / w > 1.1:    # 半身像或照片
        cx, cy, s = .5, .28, .55
    else:
        cx, cy, s = .5, .32, .5
    s = s * w; x0 = max(0, min(w - s, cx * w - s / 2)); y0 = max(0, min(h - s, cy * w - s / 2))
    return im.crop((round(x0), round(y0), round(x0 + s), round(y0 + s))).resize((160, 160))


def qing_portraits():
    from PIL import Image
    full, faces = ROOT / "qing" / "img" / "full", ROOT / "qing" / "img" / "faces"
    full.mkdir(parents=True, exist_ok=True); faces.mkdir(parents=True, exist_ok=True)
    cf = ROOT / "data" / "portraits_qing.json"
    credits = json.loads(cf.read_text(encoding="utf-8")) if cf.exists() else {}
    for key, title in QING:
        src = full / f"{key}.jpg"
        if not src.exists():
            r = wiki_image(key, title)
            if not r:   # 英文维基没有可用的公有领域画像：再试中文维基，并接受署名许可
                time.sleep(1); r = wiki_image(key, key, lang="zh", allow_cc=True)
            if not r:
                continue
            im = Image.open(io.BytesIO(r[0])).convert("RGB")
            w = 360; im = im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
            im.save(src, quality=85, optimize=True)
            credits[key] = {"title": title, **r[1]}
            print(key, r[1]["file"], r[1]["license"], im.size)
            time.sleep(1)
        qing_crop(Image.open(src), key).save(faces / f"{key}_face.jpg", quality=86, optimize=True)
    cf.write_text(json.dumps(credits, ensure_ascii=False, indent=1), encoding="utf-8")
    print("清代画像", len(credits))


if __name__ == "__main__":
    import sys
    if "--qing" not in sys.argv:
        land()
        portraits()
    qing_portraits()
