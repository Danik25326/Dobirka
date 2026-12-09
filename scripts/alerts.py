#!/usr/bin/env python3
"""Активні повітряні тривоги по областях -> data/alerts.json.
Джерело: API alerts.in.ua (потрібен особистий токен: devs.alerts.in.ua). Токен тримаємо лише в секреті
репозиторію ALERTS_IN_UA_TOKEN, у код сайту він не потрапляє. Без токена скрипт нічого не робить.
Адресу API за потреби змініть змінною ALERTS_URL (перевірте за документацією сервісу)."""
import json, os, sys
from pathlib import Path
from datetime import datetime, timezone
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT
TOKEN = os.environ.get("ALERTS_IN_UA_TOKEN")
URL = os.environ.get("ALERTS_URL", "https://api.alerts.in.ua/v1/alerts/active.json")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch as F  # беремо звідти список областей
from maplib import norm

def keys_for(rid, name):
    if rid == "kyiv":
        return ["м. київ", "київ"]
    if rid == "crimea":
        return ["автономна республіка крим", "ар крим", "крим"]
    return [name.lower().replace("обл.", "область")]

IDX = {k: (rid, name) for rid, name, _ in F.REGIONS for k in keys_for(rid, name)}

def map_status(active, m):
    """Зіставляє активні тривоги з полігонами карти: області, райони (R) і громади (U). Повертає (стан, невпізнані)."""
    R, U = m["R"], m["U"]
    ridx = {(r["o"], norm(r["n"])): i for i, r in enumerate(R)}
    uidx = {}
    for j, u in enumerate(U):
        uidx.setdefault((R[u[0]]["o"], norm(u[1])), []).append(j)

    def by_prefix(table, o, n):
        stem = n[:max(3, min(6, len(n) - 3))]  # корінь: Запоріжжя -> «запорі…» ↔ Запорізька
        c = {k[1]: v for k, v in table.items() if k[0] == o and k[1].startswith(stem)}
        if not c:
            return None
        best = min(c, key=len)
        return c[best] if len(c) <= 3 else None

    whole, rs, us, x, bad = set(), set(), set(), set(), []
    for rid, a in active:
        t, n = (a.get("location_type") or "").lower(), norm(a.get("location_title") or "")
        if t == "oblast" or rid == "kyiv":
            whole.add(rid)
            continue
        if t == "raion":
            i = ridx.get((rid, n))
            if i is None:
                i = by_prefix(ridx, rid, n)
            if i is not None:
                rs.add(i)
                continue
        js = uidx.get((rid, n)) or by_prefix(uidx, rid, n)
        if js:
            us.update(js)
            continue
        i = ridx.get((rid, n))
        if i is not None:
            rs.add(i)
            continue
        x.add(rid)
        bad.append("%s | %s | %s" % (rid, t, a.get("location_title")))
    x -= whole
    return {"o": sorted(whole), "r": sorted(rs), "u": sorted(us), "x": sorted(x)}, bad

def main():
    if not TOKEN:
        print("Тривоги: токен не налаштовано, пропускаю")
        return
    req = Request(URL, headers={"Authorization": "Bearer " + TOKEN, "User-Agent": "DobirkaNazhyvo/1.0"})
    try:
        with urlopen(req, timeout=25) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        print("ПОМИЛКА API тривог:", e, file=sys.stderr)
        return
    raw = OUT / "data" / "alerts_raw.json"  # зразок повної відповіді API (один раз), щоб бачити, як подаються райони
    if not raw.exists():
        raw.parent.mkdir(parents=True, exist_ok=True)
        raw.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
    agg, active = {}, []
    for a in data.get("alerts", []):
        if a.get("alert_type") not in (None, "air_raid") or a.get("finished_at"):
            continue
        hit = IDX.get((a.get("location_oblast") or a.get("location_title") or "").strip().lower())
        if not hit:
            continue
        rid, name = hit
        active.append((rid, a))
        row = agg.setdefault(rid, {"id": rid, "name": name, "whole": False, "n": 0, "since": a.get("started_at") or ""})
        row["n"] += 1
        row["whole"] = row["whole"] or a.get("location_type") == "oblast"
        if a.get("started_at") and (not row["since"] or a["started_at"] < row["since"]):
            row["since"] = a["started_at"]
    rows = sorted(agg.values(), key=lambda x: x["name"])
    path = OUT / "data" / "alerts.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    out = {"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "regions": rows}
    mp = OUT / "data" / "map.json"
    if mp.exists():
        try:
            out["map"], bad = map_status(active, json.loads(mp.read_text("utf-8")))
            if bad:
                (OUT / "data" / "alerts_unmatched.json").write_text(json.dumps(bad, ensure_ascii=False, indent=1), "utf-8")
        except Exception as e:
            print("Карта тривог: не вдалося зіставити з контурами:", e, file=sys.stderr)
    path.write_text(json.dumps(out, ensure_ascii=False), "utf-8")
    print("Тривоги: активні в %d областях" % len(rows))

main()
