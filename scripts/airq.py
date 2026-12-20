#!/usr/bin/env python3
"""Якість повітря по областях -> data/air.json (Open-Meteo Air Quality API, дані моделі CAMS; CC BY 4.0).
Запити робить бот, а не браузер відвідувача. Оновлюється не частіше разу на ~55 хв. FORCE_AIR=1 — примусово."""
import json, os, sys, time
from pathlib import Path
from datetime import datetime, timezone
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT
URL = os.environ.get("AIRQ_URL", "https://air-quality-api.open-meteo.com/v1/air-quality")
CITIES = {
 "kyiv": (50.45, 30.52, "м. Київ"), "kyivska": (49.80, 30.12, "Київська обл."), "vinnytsia": (49.23, 28.47, "Вінницька обл."),
 "volyn": (50.75, 25.34, "Волинська обл."), "dnipro": (48.46, 35.05, "Дніпропетровська обл."), "donetsk": (48.87, 37.62, "Донецька обл."),
 "zhytomyr": (50.25, 28.66, "Житомирська обл."), "zakarpattia": (48.62, 22.29, "Закарпатська обл."), "zaporizhzhia": (47.84, 35.14, "Запорізька обл."),
 "ivanofrankivsk": (48.92, 24.71, "Івано-Франківська обл."), "kirovohrad": (48.51, 32.26, "Кіровоградська обл."), "luhansk": (48.95, 38.49, "Луганська обл."),
 "lviv": (49.84, 24.03, "Львівська обл."), "mykolaiv": (46.97, 32.00, "Миколаївська обл."), "odesa": (46.48, 30.73, "Одеська обл."),
 "poltava": (49.59, 34.55, "Полтавська обл."), "rivne": (50.62, 26.25, "Рівненська обл."), "sumy": (50.91, 34.80, "Сумська обл."),
 "ternopil": (49.55, 25.59, "Тернопільська обл."), "kharkiv": (49.99, 36.23, "Харківська обл."), "kherson": (46.64, 32.62, "Херсонська обл."),
 "khmelnytskyi": (49.42, 26.99, "Хмельницька обл."), "cherkasy": (49.44, 32.06, "Черкаська обл."), "chernivtsi": (48.29, 25.94, "Чернівецька обл."),
 "chernihiv": (51.50, 31.29, "Чернігівська обл."), "crimea": (44.95, 34.10, "АР Крим"),
}

def main():
    path = OUT / "data" / "air.json"
    if path.exists() and not os.environ.get("FORCE_AIR") and time.time() - path.stat().st_mtime < 55 * 60:
        print("Повітря: ще свіже, пропускаю")
        return
    ids = list(CITIES)
    q = "?latitude=%s&longitude=%s&current=european_aqi,pm2_5,pm10&timezone=auto" % (
        ",".join(str(CITIES[i][0]) for i in ids), ",".join(str(CITIES[i][1]) for i in ids))
    try:
        with urlopen(Request(URL + q, headers={"User-Agent": "DobirkaNazhyvo/1.0"}), timeout=40) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        print("ПОМИЛКА якості повітря:", e, file=sys.stderr)
        return
    if isinstance(data, dict):
        data = [data]
    cities = {}
    for rid, d in zip(ids, data):
        c = d.get("current") or {}
        if c.get("european_aqi") is None:
            continue
        cities[rid] = {"aqi": int(round(c["european_aqi"])), "pm25": round(c.get("pm2_5") or 0, 1), "pm10": round(c.get("pm10") or 0, 1), "n": CITIES[rid][2]}
    if not cities:
        print("Повітря: порожня відповідь", file=sys.stderr)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "cities": cities}, ensure_ascii=False), "utf-8")
    print("Повітря: оновлено для %d областей" % len(cities))

main()
