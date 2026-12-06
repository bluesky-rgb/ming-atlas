"""今日中国国界（示意）：取 Natural Earth 1:1000 万“中国视角”国界（ne_10m_admin_0_countries_chn，公有领域），
合并中国大陆、台湾、香港、澳门，简化后存成 data/modern_china.json，供清朝地图画虚线对比。

“中国视角”版本按中国的主张绘制陆地边界（含藏南、阿克赛钦）。南海诸岛在这个比例尺下不画。

    python tools/modern_border.py           # 在 GitHub Actions 上运行；已有则跳过
    python tools/modern_border.py --force
"""
import io
import json
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

from shapely.geometry import shape, mapping
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "modern_china.json"
GEOJSON = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_admin_0_countries_chn.geojson"
SHPZIP = "https://naciscdn.org/naturalearth/10m/cultural/ne_10m_admin_0_countries_chn.zip"
CODES = {"CHN", "TWN", "HKG", "MAC"}
OUT_SCS = ROOT / "data" / "scs_china.json"
MARITIME = ["https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_admin_0_boundary_lines_maritime_indicator_chn.geojson",
            "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_admin_0_boundary_lines_maritime_indicator_chn.geojson"]
SCS_BOX = (105.0, 2.5, 124.5, 24.0)   # 南海诸岛插图范围（经度、纬度）


def get(url):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ming-atlas/1.0"}), timeout=180) as r:
                return r.read()
        except Exception as e:
            print("retry", url, e); time.sleep(4 * (i + 1))
    return None


def features():
    raw = get(GEOJSON)
    if raw:
        print("读取 GeoJSON", GEOJSON)
        for f in json.loads(raw)["features"]:
            yield f["properties"], f["geometry"]
        return
    import shapefile  # pyshp
    print("读取 Shapefile", SHPZIP)
    z = zipfile.ZipFile(io.BytesIO(get(SHPZIP)))
    base = next(n[:-4] for n in z.namelist() if n.endswith(".shp"))
    r = shapefile.Reader(shp=io.BytesIO(z.read(base + ".shp")), dbf=io.BytesIO(z.read(base + ".dbf")))
    names = [f[0] for f in r.fields[1:]]
    for sr in r.iterShapeRecords():
        yield dict(zip(names, sr.record)), sr.shape.__geo_interface__


def scs(china_geoms):
    """南海诸岛插图用：中国视角的海上断续线 + 南海中属中国的岛屿位置。"""
    x0, y0, x1, y1 = SCS_BOX
    lines, src = [], None
    for u in MARITIME:
        raw = get(u)
        if not raw:
            continue
        src = u
        for f in json.loads(raw)["features"]:
            g = shape(f["geometry"])
            for part in ([g] if g.geom_type == "LineString" else list(getattr(g, "geoms", []))):
                pts = [[round(x, 3), round(y, 3)] for x, y in part.coords if x0 - 3 <= x <= x1 + 3 and y0 - 3 <= y <= y1 + 6]
                if len(pts) >= 2:
                    lines.append(pts)
        break
    islands = []
    for g in china_geoms:
        for p in ([g] if g.geom_type == "Polygon" else list(g.geoms)):
            c = p.representative_point()
            if x0 <= c.x <= x1 and y0 <= c.y <= 21.0 and p.area < 0.5 and not (108.5 <= c.x <= 111.2 and 18 <= c.y <= 20.3):   # 去掉海南岛本身
                islands.append([round(c.x, 3), round(c.y, 3)])
    OUT_SCS.write_text(json.dumps({"source": (src or "") + " ; islands: ne_10m_admin_0_countries_chn", "dashes": lines, "islands": islands},
                                  ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("南海诸岛：断续线", len(lines), "段，岛屿", len(islands), "处，来源", src)


def main():
    if OUT.exists() and OUT_SCS.exists() and "--force" not in sys.argv:
        print("今日国界与南海诸岛已存在，跳过"); return
    geoms, used, scs_g = [], [], []
    for props, geom in features():
        code = props.get("ADM0_A3") or props.get("SOV_A3") or ""
        name = str(props.get("NAME") or props.get("ADMIN") or "")
        if code in CODES:
            geoms.append(shape(geom)); used.append(f"{code}:{props.get('NAME_ZH') or props.get('NAME')}")
        elif any(k in name for k in ("Spratly", "Paracel", "Scarborough")):   # 南海诸岛若单列，也收进插图
            scs_g.append(shape(geom)); used.append(f"{code}:{name}（仅用于南海插图）")
    assert geoms, "没找到中国的国界"
    scs(geoms + scs_g)
    g = unary_union(geoms).simplify(0.02, preserve_topology=True)
    polys = [g] if g.geom_type == "Polygon" else list(g.geoms)
    rings = []
    for p in polys:
        if p.area < 0.02:   # 小岛在这个比例尺下不画
            continue
        rings.append([[round(x, 3), round(y, 3)] for x, y in p.exterior.coords])
    OUT.write_text(json.dumps({"source": "Natural Earth 1:10m admin 0 countries, China point of view (public domain)",
                               "parts": used, "rings": rings}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("今日国界", used, "环", len(rings), "点", sum(len(r) for r in rings))


if __name__ == "__main__":
    main()
