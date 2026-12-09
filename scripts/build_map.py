#!/usr/bin/env python3
"""Будує data/map.json: детальну карту України (області → райони → громади) з відкритих кордонів OCHA COD-AB.
Запускається в GitHub Actions (потрібна мережа). Якщо data/map.json уже є і свіжий (< 45 днів), нічого не робить;
FORCE_MAP=1 перебудовує. Діагностика пишеться в data/map_report.json.
Мережеві збої повторюються з паузами (MAP_TRIES, MAP_RETRY_DELAY). У MAP_ADM3_URL / MAP_ADM1_URL можна вказати кілька адрес
через пробіл: береться перша, що відповіла.
Джерела (адреси можна замінити змінними MAP_ADM3_URL / MAP_ADM1_URL, у тому числі на file://):
  громади (адмінрівень 3, містять назви області, району й громади): WFP ArcGIS, шар 8
  області (для чітких меж і підписів): UNDP ArcGIS, шар 4"""
import io, json, math, os, socket, sys, time, zipfile
from pathlib import Path
from datetime import datetime, timezone
import re
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from urllib.parse import urlencode, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch as F
from maplib import norm, region_keys, oblast_id

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT
W, PAD, TOL_U, TOL_O = 2000, 30, 0.8, 0.6   # ширина полотна, поле, допуски спрощення (у пікселях полотна)
ADM3 = os.environ.get("MAP_ADM3_URL", "https://gis.wfp.org/arcgis/rest/services/Hosted/UKR_Admin3_Hromada/FeatureServer/8/query")
ADM1 = os.environ.get("MAP_ADM1_URL", "https://geosmarthosting.undp.org/arcgis/rest/services/Hosted/ukr_admbnda_adm1_sspe_20240416/FeatureServer/4/query")
UA = {"User-Agent": "Mozilla/5.0 (compatible; DobirkaNazhyvo/1.0)"}

class SourceError(RuntimeError):
    pass

def fetch_bytes(url, timeout=120):
    """Завантажує URL. Збої мережі (таймаут, 5xx, 429) повторює з наростаючою паузою;
    MAP_TRIES / MAP_RETRY_DELAY (за замовчуванням 5 спроб, пауза 5, 10, 20, 40 с).
    Якщо ім'я хоста не існує (DNS), більше двох спроб немає сенсу."""
    tries = max(1, int(os.environ.get("MAP_TRIES", "5")))
    delay = float(os.environ.get("MAP_RETRY_DELAY", "5"))
    host = urlparse(url).netloc or url
    last = None
    i = 0
    while i < tries:
        dns = False
        try:
            with urlopen(Request(url, headers=UA), timeout=timeout) as r:
                return r.read()
        except HTTPError as e:
            last = e
            if 400 <= e.code < 500 and e.code != 429:
                raise SourceError("%s: HTTP %d" % (host, e.code))  # повторювати марно
        except Exception as e:
            last = e
            dns = isinstance(getattr(e, "reason", None), socket.gaierror)
        print("Карта: спроба %d/%d, %s: %s" % (i + 1, tries, host, last), flush=True)
        if dns:
            tries = min(tries, 2)
        i += 1
        if i < tries:
            time.sleep(delay * 2 ** (i - 1))
    raise SourceError("%s недоступний після %d спроб: %s" % (host, i, last))

def get_json(url):
    try:
        return json.loads(fetch_bytes(url).decode("utf-8"))
    except ValueError as e:
        raise SourceError("%s: відповідь не є JSON (%s)" % (urlparse(url).netloc, e))

def features(base):
    """GeoJSON-об’єкти з файлу file:// або з ArcGIS /query (із сторінками, якщо потрібно)."""
    if base.startswith("file://") or base.endswith((".geojson", ".json")):
        return get_json(base)["features"]
    out, offset = [], 0
    while True:
        q = {"where": "1=1", "outFields": "*", "outSR": 4326, "geometryPrecision": 4, "maxAllowableOffset": 0.003,
             "f": "geojson", "resultOffset": offset, "resultRecordCount": 1000, "orderByFields": "objectid"}
        try:
            d = get_json(base + "?" + urlencode(q))
        except SourceError as e:
            if "HTTP 400" not in str(e):
                raise
            d = {"error": str(e)}
        if "error" in d:  # деякі сервери не приймають orderByFields: пробуємо без нього
            q.pop("orderByFields")
            d = get_json(base + "?" + urlencode(q))
            if "error" in d:
                raise SourceError("помилка джерела кордонів %s: %s" % (urlparse(base).netloc, d["error"]))
        fs = d.get("features", [])
        out += fs
        if len(fs) < 1000 and not d.get("exceededTransferLimit"):
            break
        offset += len(fs)
        if not fs or offset > 20000:
            break
    return out

UNDP_DIR = os.environ.get("MAP_UNDP_DIR", "https://geosmarthosting.undp.org/arcgis/rest/services")

def discover_adm3():
    """Шукає в каталозі UNDP шари кордонів громад (ukr_admbnda_adm3*), найновіші першими."""
    d = get_json(UNDP_DIR + "/Hosted?f=json")
    names = sorted((x["name"] for x in d.get("services", [])
                    if x.get("type") == "FeatureServer" and re.search(r"ukr_admbnda_adm3", x.get("name", ""), re.I)), reverse=True)
    out = []
    for n in names:
        meta = get_json("%s/%s/FeatureServer?f=json" % (UNDP_DIR, n))
        out += ["%s/%s/FeatureServer/%d/query" % (UNDP_DIR, n, l["id"]) for l in meta.get("layers", [])]
    print("Карта: у каталозі UNDP знайдено шарів громад: %d" % len(out), flush=True)
    return out

def has_fields(fs, *names):
    return bool(fs) and any(prop(f.get("properties"), *names) for f in fs[:20])

HDX_PKG = os.environ.get("MAP_HDX_PKG", "https://data.humdata.org/api/3/action/package_show?id=cod-ab-ukr")

CYR = re.compile("[А-Яа-яІіЇїЄєҐґ]")

def ua_props(props):
    """Нова схема COD-AB: adm3_name (англ.), adm3_name1 (укр.), adm3_name2 (рос.) тощо. Додає adm{1,2,3}_ua з першого
    поля рівня, де значення кирилицею (адм. рівень визначаємо за префіксом ім'я поля)."""
    out = dict(props)
    for lvl in (1, 2, 3):
        for k, v in props.items():
            if re.fullmatch(r"adm(in)?%d_(name\d*|ua|uk)" % lvl, k) and isinstance(v, str) and CYR.search(v):
                out["adm%d_ua" % lvl] = v
                break
    return out

def load_hdx():
    """Запасний шлях: офіційний набір OCHA COD-AB Ukraine з HDX (shapefile у zip). Повертає (громади, області)."""
    try:
        import shapefile  # pyshp: pip install pyshp
    except ImportError:
        raise SourceError("немає пакета pyshp (pip install pyshp)")
    pk = get_json(HDX_PKG).get("result", {})
    res = [r for r in pk.get("resources", []) if str(r.get("url", "")).lower().split("?")[0].endswith(".zip")]
    print("Карта: HDX, zip-ресурси: %s" % ", ".join(r.get("name", "?") for r in res), flush=True)
    res.sort(key=lambda r: 0 if re.search(r"shp", (r.get("name", "") + r.get("url", "")), re.I) else 1)

    def shp(z, hit):
        base = hit[:-4]
        part = lambda ext: io.BytesIO(z.read([n for n in z.namelist() if n.lower() == (base + ext).lower()][0]))
        sf = shapefile.Reader(shp=part(".shp"), shx=part(".shx"), dbf=part(".dbf"), encoding="utf-8")
        print("Карта: HDX, шар %s, поля: %s" % (hit, ", ".join(f[0] for f in sf.fields[1:])), flush=True)
        return sf

    def read(z, lvl):
        pat = r"adm(in)?%d" % lvl
        hits = [n for n in z.namelist() if re.search(pat + r"[^/]*\.shp$", n, re.I)]
        if not hits:
            return None
        sf = shp(z, hits[0])
        return [{"type": "Feature", "properties": ua_props({k.lower(): v for k, v in sr.record.as_dict().items()}),
                 "geometry": sr.shape.__geo_interface__} for sr in sf.shapeRecords()]

    def read_caps(z):
        """Адмінцентри (точки): назва кирилицею, координати, рівень (1 — центр області, 2 — району, 3 — громади)."""
        hits = [n for n in z.namelist() if re.search(r"capitals?[^/]*\.shp$", n, re.I)]
        out = []
        if not hits:
            return out
        try:
            for sr in shp(z, hits[0]).shapeRecords():
                g = sr.shape.__geo_interface__
                c = g.get("coordinates") if g else None
                while c and isinstance(c[0], (list, tuple)):
                    c = c[0]
                pr = {k.lower(): v for k, v in sr.record.as_dict().items()}
                name = None
                for k, v in pr.items():
                    if "name" in k and isinstance(v, str) and CYR.search(v):
                        name = v.strip()
                        if k.endswith("name1"):
                            break
                lvl = 3
                for k in ("level", "adm_level", "admlevel", "admin_level"):
                    if str(pr.get(k, "")).replace(".0", "").isdigit():
                        lvl = int(float(pr[k]))
                        break
                if name and c and len(c) >= 2:
                    out.append({"n": name, "lon": c[0], "lat": c[1], "l": lvl})
            print("Карта: HDX, адмінцентрів з кириличною назвою: %d" % len(out), flush=True)
        except Exception as e:
            print("Карта: адмінцентри не прочитано (%s)" % e, flush=True)
        return out

    for r in res:
        try:
            z = zipfile.ZipFile(io.BytesIO(fetch_bytes(r["url"], 300)))
        except Exception as e:
            print("Карта: HDX, %s не відкрився (%s)" % (r.get("name"), e), flush=True)
            continue
        print("Карта: HDX, вміст %s: %s" % (r.get("name"), ", ".join(z.namelist()[:25])), flush=True)
        f3, f1 = read(z, 3), read(z, 1)
        caps = read_caps(z)
        if not has_fields(f1, "adm1_ua"):
            f1 = None  # області візьмемо з UNDP
        if has_fields(f3, "adm3_ua", "admin3name_ua"):
            print("Карта: HDX, ресурс %s: громад %d" % (r.get("name"), len(f3)), flush=True)
            return f3, f1, caps
        print("Карта: у ресурсі %s немає потрібних шарів" % r.get("name"), flush=True)
    raise SourceError("HDX: не знайдено zip із кордонами громад")

def features_any(spec, need=None, discover=None):
    """spec — одна адреса або кілька (через пробіл, | або новий рядок): беремо першу, що відповіла
    і містить поля need. discover — функція, що повертає додаткові адреси, якщо жодна зі spec не спрацювала."""
    errs, tried = [], set()
    def attempt(u):
        tried.add(u)
        try:
            fs = features(u)
            if need and not has_fields(fs, *need):
                raise SourceError("у шарі %s немає полів %s" % (urlparse(u).netloc, "/".join(need)))
            print("Карта: джерело %s, об’єктів %d" % (urlparse(u).netloc + urlparse(u).path[-40:], len(fs)), flush=True)
            return fs
        except Exception as e:
            errs.append(str(e))
            print("Карта: джерело не спрацювало (%s)" % e, flush=True)
    for u in [u for u in re.split(r"[\s|]+", spec.strip()) if u]:
        fs = attempt(u)
        if fs:
            return fs
    if discover:
        try:
            for u in [u for u in discover() if u not in tried]:
                fs = attempt(u)
                if fs:
                    return fs
        except Exception as e:
            errs.append("пошук у каталозі: %s" % e)
            print("Карта: пошук у каталозі не вдався (%s)" % e, flush=True)
    raise SourceError("; ".join(errs) or "не вказано жодного джерела")

def prop(p, *names):
    low = {k.lower(): v for k, v in (p or {}).items()}
    for n in names:
        if low.get(n.lower()):
            return str(low[n.lower()])
    return ""

def merc(lat):
    return math.degrees(math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)))

def rings_of(geom):
    if not geom:
        return []
    c = geom["coordinates"]
    if geom["type"] == "Polygon":
        return [r for r in c]
    if geom["type"] == "MultiPolygon":
        return [r for poly in c for r in poly]
    return []

def dp(pts, tol):
    """Спрощення Дугласа-Пойкера (ітеративне) для замкненого кільця; повертає список точок без дубля кінця."""
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    n = len(pts)
    if n <= 4:
        return pts
    far = max(range(n), key=lambda i: (pts[i][0] - pts[0][0]) ** 2 + (pts[i][1] - pts[0][1]) ** 2)
    keep = [False] * n
    keep[0] = keep[far] = True
    stack = [(0, far), (far, n)]
    while stack:
        a, b = stack.pop()
        ax, ay = pts[a]
        bx, by = pts[b % n]
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy) or 1e-9
        best, bi = -1, -1
        for i in range(a + 1, b):
            d = abs(dy * (pts[i][0] - ax) - dx * (pts[i][1] - ay)) / L
            if d > best:
                best, bi = d, i
        if best > tol:
            keep[bi] = True
            stack += [(a, bi), (bi, b)]
    return [p for p, k in zip(pts, keep) if k]

def area(r):
    return sum(r[i][0] * r[(i + 1) % len(r)][1] - r[(i + 1) % len(r)][0] * r[i][1] for i in range(len(r))) / 2

def to_d(rings_px, tol):
    parts, bb = [], [1e9, 1e9, -1e9, -1e9]
    big = (0, None)
    for r in rings_px:
        s = dp(r, tol)
        s = [(round(x), round(y)) for x, y in s]
        s = [p for i, p in enumerate(s) if i == 0 or p != s[i - 1]]
        if len(s) < 3 or abs(area(s)) < tol * tol * 2:
            continue
        for x, y in s:
            bb = [min(bb[0], x), min(bb[1], y), max(bb[2], x), max(bb[3], y)]
        if abs(area(s)) > big[0]:
            big = (abs(area(s)), s)
        d = "M%d %dl" % s[0] + " ".join("%d %d" % (s[i][0] - s[i - 1][0], s[i][1] - s[i - 1][1]) for i in range(1, len(s))) + "z"
        parts.append(d)
    return "".join(parts), bb, big[1]

def centroid(r):
    if not r:
        return None
    a = area(r)
    if abs(a) < 1e-6:
        return [sum(p[0] for p in r) // len(r), sum(p[1] for p in r) // len(r)]
    cx = sum((r[i][0] + r[(i + 1) % len(r)][0]) * (r[i][0] * r[(i + 1) % len(r)][1] - r[(i + 1) % len(r)][0] * r[i][1]) for i in range(len(r))) / (6 * a)
    cy = sum((r[i][1] + r[(i + 1) % len(r)][1]) * (r[i][0] * r[(i + 1) % len(r)][1] - r[(i + 1) % len(r)][0] * r[i][1]) for i in range(len(r))) / (6 * a)
    return [int(cx), int(cy)]

def main():
    path, rep_path = OUT / "data" / "map.json", OUT / "data" / "map_report.json"
    if path.exists() and not os.environ.get("FORCE_MAP") and time.time() - path.stat().st_mtime < 45 * 86400:
        print("Карта: data/map.json свіжий, пропускаю")
        return
    keys = region_keys(F.REGIONS)
    rname = {rid: name for rid, name, _ in F.REGIONS}
    f1, caps = None, []
    try:
        f3 = features_any(ADM3, ("admin3name_ua", "adm3_ua"), discover_adm3)
    except SourceError as e:
        print("Карта: основні джерела громад не відповіли, пробую HDX (%s)" % e, flush=True)
        f3, f1, caps = load_hdx()
    if not f1:
        f1 = features_any(ADM1, ("adm1_ua", "admin1name_ua"))

    print("Карта: завантажено громад %d, областей %d" % (len(f3), len(f1)))
    # межі полотна — за всіма точками
    lon0 = lat0 = 1e9; lon1 = lat1 = -1e9
    for f in f3 + f1:
        for r in rings_of(f.get("geometry")):
            for lon, lat in r:
                lon0, lon1, lat0, lat1 = min(lon0, lon), max(lon1, lon), min(lat0, lat), max(lat1, lat)
    k = (W - 2 * PAD) / (lon1 - lon0)
    my0, my1 = merc(lat0), merc(lat1)
    H = int((my1 - my0) * k + 2 * PAD)
    proj = lambda r: [((lon - lon0) * k + PAD, (my1 - merc(lat)) * k + PAD) for lon, lat in r]
    report = {"громад_у_джерелі": len(f3), "областей_у_джерелі": len(f1), "невпізнані_області": [], "приклади_громад": []}
    # області
    O, oi = [], {}
    for f in f1:
        p = f.get("properties", {})
        nm = prop(p, "adm1_ua", "admin1name_ua", "name_ua", "name")
        rid = oblast_id(nm, keys)
        if not rid:
            report["невпізнані_області"].append(nm)
            continue
        d, bb, bigring = to_d([proj(r) for r in rings_of(f["geometry"])], TOL_O)
        if rid in oi:
            o = O[oi[rid]]
            o["d"] += d
            o["b"] = [min(o["b"][0], bb[0]), min(o["b"][1], bb[1]), max(o["b"][2], bb[2]), max(o["b"][3], bb[3])]
            continue
        oi[rid] = len(O)
        O.append({"id": rid, "n": rname.get(rid, nm), "d": d, "b": bb, "c": centroid(bigring)})
    # громади
    R, ri, U, UA_AREA = [], {}, [], []
    for f in f3:
        p = f.get("properties", {})
        ob = oblast_id(prop(p, "admin1name_ua", "adm1_ua"), keys)
        if not ob:
            report["невпізнані_області"].append(prop(p, "admin1name_ua", "adm1_ua"))
            continue
        rn = prop(p, "admin2name_ua", "adm2_ua") or prop(p, "admin2pcode", "adm2_pcode")
        hn = prop(p, "admin3name_ua", "adm3_ua") or prop(p, "admin3pcode", "adm3_pcode")
        d, _, big = to_d([proj(r) for r in rings_of(f.get("geometry"))], TOL_U)
        if not d:
            continue
        cen = centroid(big) or [0, 0]
        key = (ob, norm(rn))
        if key not in ri:
            ri[key] = len(R)
            R.append({"o": ob, "n": rn})
        U.append([ri[key], hn, d, cen[0], cen[1]])
        UA_AREA.append(abs(area(big)) if big else 0)
        if len(report["приклади_громад"]) < 6:
            report["приклади_громад"].append([rname.get(ob), rn, hn])
    report["областей_без_контуру"] = sorted(set(rname) - set(oi))
    if not O or not U:
        sys.exit("Карта: порожній результат (перевірте джерела), data/map.json не змінено")
    # населені пункти: [назва, x, y, рівень, «вага» — площа найближчої громади] — для підписів на карті при наближенні
    P, seen = [], set()
    if caps:
        cx = [(u[3], u[4]) for u in U]
        for c in sorted(caps, key=lambda c: c["l"]):
            x, y = proj([(c["lon"], c["lat"])])[0]
            key = (c["n"], round(x / 6), round(y / 6))
            if key in seen or not (0 <= x <= W and 0 <= y <= H):
                continue
            seen.add(key)
            j = min(range(len(cx)), key=lambda i: (cx[i][0] - x) ** 2 + (cx[i][1] - y) ** 2) if cx else 0
            P.append([c["n"], round(x), round(y), c["l"], round(UA_AREA[j]) if UA_AREA else 0])
    report["населених_пунктів"] = len(P)
    m = {"v": 1, "w": W, "h": H, "O": O, "R": R, "U": U, "P": P,
         "src": "Кордони: OCHA COD-AB Ukraine (через WFP та UNDP)", "built": datetime.now(timezone.utc).strftime("%Y-%m-%d")}
    txt = json.dumps(m, ensure_ascii=False, separators=(",", ":"))
    report.update({"областей": len(O), "районів": len(R), "громад": len(U), "розмір_КБ": round(len(txt.encode()) / 1024)})
    (OUT / "data").mkdir(parents=True, exist_ok=True)
    path.write_text(txt, "utf-8")
    rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=1), "utf-8")
    print("Карта: областей %d, районів %d, громад %d, населених пунктів %d, %d КБ" % (len(O), len(R), len(U), len(P), report["розмір_КБ"]))

if __name__ == "__main__":
    try:
        main()
    except SourceError as e:
        sys.exit("Карта: не вдалося завантажити кордони, data/map.json не змінено. %s" % e)
