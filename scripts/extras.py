#!/usr/bin/env python3
"""Додатки сайту (нічого не змінює у ваших файлах, лише створює нові):
  • RSS по областях: feeds/oblast-<id>.xml та сторінка /rss/ зі списком усіх стрічок
  • «Головне за добу»: /golovne/ (+ /golovne/РРРР-ММ-ДД/) і RSS feeds/golovne.xml
  • «Стан джерел»: /status/ і data/status.json
  • додає нові адреси в sitemap.xml
Використання: python scripts/extras.py [папка-репозиторію]"""
import json, html as H, re, sys
from pathlib import Path
from datetime import datetime, timezone, timedelta
from email.utils import format_datetime
try:
    from zoneinfo import ZoneInfo
    KYIV = ZoneInfo("Europe/Kyiv")
except Exception:
    KYIV = timezone(timedelta(hours=2))

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT
esc = lambda s: H.escape(str(s), quote=True)
MONTHS = ["січня", "лютого", "березня", "квітня", "травня", "червня", "липня", "серпня", "вересня", "жовтня", "листопада", "грудня"]
day_label = lambda ds: "%d %s %d року" % (int(ds[8:10]), MONTHS[int(ds[5:7]) - 1], int(ds[:4]))

def jload(p, default=None):
    try:
        return json.loads(Path(p).read_text("utf-8"))
    except Exception:
        return default

def write(p, txt):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists() or p.read_text("utf-8") != txt:
        p.write_text(txt, "utf-8")

cfg = jload(OUT / "feeds.json", {"site": {"url": "https://dobirka.pp.ua/", "description": ""}, "topics": []})
BASE = cfg["site"]["url"].rstrip("/") + "/"
NOW = datetime.now(timezone.utc)
NOW_K = NOW.astimezone(KYIV)

# ---------------- спільна оболонка сторінки ----------------
STYLE = ("<style>.dot{display:inline-block;width:11px;height:11px;border-radius:50%;margin-right:8px;vertical-align:-1px}"
         ".dot.ok{background:#2E9E4F}.dot.warn{background:#F2B705}.dot.bad{background:#C62A25}.dot.na{background:#9AA7B4}"
         ".st td{padding:9px 8px;border-bottom:1px solid var(--line);vertical-align:top}.st{width:100%;border-collapse:collapse;font-size:15px}"
         ".st small{color:var(--muted);display:block}.dg{list-style:none;padding:0;margin:0}.dg li{padding:14px 0;border-bottom:1px solid var(--line)}"
         ".dg h3{font:700 18px/1.35 Onest,system-ui,sans-serif;margin:0 0 6px}.dg .src a{color:var(--link);margin-right:10px;font-size:14px}"
         ".dg img{width:100%;max-width:520px;border-radius:10px;margin-bottom:8px;aspect-ratio:16/9;object-fit:cover}"
         ".rl a{color:var(--link)}.rl li{padding:4px 0}</style>")

def shell(title, desc, canon, h1, lede, body):
    return f'''<!DOCTYPE html>
<html lang="uk">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(canon)}">
<link rel="icon" href="/favicon.ico" sizes="48x48"><link rel="icon" type="image/svg+xml" href="/favicon.svg">
<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png"><link rel="manifest" href="/site.webmanifest">
<meta name="theme-color" content="#13202C">
<meta property="og:type" content="website"><meta property="og:site_name" content="Добірка Наживо"><meta property="og:locale" content="uk_UA">
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{esc(canon)}">
<meta property="og:image" content="{esc(BASE)}og-image.png"><meta name="twitter:card" content="summary_large_image">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Onest:wght@400;500;700&family=Unbounded:wght@600;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/style.css">
<script src="/analytics.js" defer></script>
{STYLE}
</head>
<body>
<header><div class="wrap"><div class="top">
  <a class="logo" href="/" aria-label="Добірка Наживо, на головну"><span class="mark" aria-hidden="true">Д<i></i></span><span class="name">Добірка Наживо<small>Новини з усієї України в одному місці</small></span></a>
  <span class="acts"><a class="ibtn" href="/rss/" aria-label="Усі RSS-стрічки" title="RSS"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 11a8 8 0 0 1 8 8M5 5a14 14 0 0 1 14 14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/><circle cx="6" cy="18" r="1.8" fill="currentColor"/></svg></a></span>
</div></div></header>
<div class="wrap"><main class="single">
<h1>{esc(h1)}</h1>
<p class="lede">{esc(lede)}</p>
{body}
</main></div>
<footer><div class="wrap"><div class="row"><a href="/">Головна</a><a href="/golovne/">Головне за добу</a><a href="/status/">Стан джерел</a><a href="/rss/">RSS</a><a href="/info.html#privacy">Політика конфіденційності</a></div>
<div>© Добірка Наживо. Показуємо заголовок, короткий опис і посилання на першоджерело. Усі права на матеріали належать їхнім авторам.</div></div></footer>
</body>
</html>
'''

def rss(title, link, desc, items):
    rows = []
    for i in items:
        rows.append("<item><title>%s</title><link>%s</link><guid isPermaLink=\"%s\">%s</guid><pubDate>%s</pubDate><category>%s</category><description>%s</description></item>" % (
            esc(i["title"]), esc(i["link"]), "true" if i.get("perma", True) else "false", esc(i["guid"]), format_datetime(i["date"]), esc(i.get("cat", "")), esc(i.get("desc", i["title"]))))
    last = items[0]["date"] if items else NOW
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>%s</title><link>%s</link><description>%s</description>'
            '<language>uk</language><lastBuildDate>%s</lastBuildDate>%s</channel></rss>\n') % (esc(title), esc(link), esc(desc), format_datetime(last), "".join(rows))

def pdate(s):
    try:
        d = datetime.fromisoformat(s)
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except Exception:
        return NOW

# ---------------- 1. RSS по областях ----------------
news = jload(OUT / "data" / "news.json", {"items": [], "regions": [], "topics": [], "top": []})
region_feeds = []
for r in news.get("regions", []):
    rows = jload(OUT / "data" / "region" / (r["id"] + ".json"), [])
    if not rows:
        continue
    rows = sorted(rows, key=lambda x: x["d"], reverse=True)[:50]
    items = [{"title": x["t"], "link": x["u"], "guid": x["u"], "date": pdate(x["d"]), "cat": x.get("s", ""), "desc": x.get("x") or x["t"]} for x in rows]
    write(OUT / "feeds" / ("oblast-%s.xml" % r["id"]), rss("Добірка Наживо — %s" % r["name"], BASE, "Новини: %s. Заголовки й посилання на першоджерела." % r["name"], items))
    region_feeds.append((r["id"], r["name"]))

# ---------------- 2. «Головне за добу» ----------------
dgdir = OUT / "data" / "digests"
dgdir.mkdir(parents=True, exist_ok=True)
for d in ("golovne", "status", "rss", "feeds"):   # завжди існують, щоб git add не падав
    (OUT / d).mkdir(parents=True, exist_ok=True)
today = NOW_K.strftime("%Y-%m-%d")
top = news.get("top", [])
existing = sorted(p.stem for p in dgdir.glob("*.json"))
if len(top) >= 3 and not (dgdir / (today + ".json")).exists() and (NOW_K.hour >= 8 or not existing):
    write(dgdir / (today + ".json"), json.dumps({"date": today, "made": NOW.isoformat(timespec="seconds"), "items": top[:10]}, ensure_ascii=False))
days = sorted(p.stem for p in dgdir.glob("*.json"))[-60:]

def digest_html(d):
    lis = []
    for n, it in enumerate(d["items"], 1):
        img = '<img src="%s" alt="" loading="lazy" referrerpolicy="no-referrer">' % esc(it["i"]) if it.get("i") else ""
        srcs = "".join('<a href="%s" target="_blank" rel="noopener noreferrer">%s</a>' % (esc(l["u"]), esc(l["s"])) for l in it.get("l", []))
        lis.append('<li>%s<h3>%d. <a href="%s" target="_blank" rel="noopener noreferrer">%s</a></h3><div class="src">Пишуть %d %s: %s</div></li>' % (
            img, n, esc(it["u"]), esc(it["t"]), it["n"], "видання" if it["n"] < 5 else "видань", srcs))
    return '<ol class="dg">%s</ol>' % "".join(lis)

new_urls = []
for ds in days:
    d = jload(dgdir / (ds + ".json"))
    if not d:
        continue
    prev = [x for x in days if x < ds][-1:] ; nxt = [x for x in days if x > ds][:1]
    nav = " · ".join(([ '<a href="/golovne/%s/">← %s</a>' % (prev[0], esc(day_label(prev[0])))] if prev else []) + ['<a href="/golovne/">Усі дні</a>'] + (['<a href="/golovne/%s/">%s →</a>' % (nxt[0], esc(day_label(nxt[0])))] if nxt else []))
    body = '<p class="lede">%s</p>%s' % (nav, digest_html(d))
    write(OUT / "golovne" / ds / "index.html", shell("Головне за добу — %s | Добірка Наживо" % day_label(ds),
          "Найважливіші події за добу, які висвітлили кілька українських видань: %s." % day_label(ds), BASE + "golovne/%s/" % ds,
          "Головне за добу: %s" % day_label(ds), "Події, про які писали щонайменше два видання. Заголовки й посилання на першоджерела.", body))
    new_urls.append("golovne/%s/" % ds)
if days:
    last = jload(dgdir / (days[-1] + ".json"))
    older = "".join('<li><a href="/golovne/%s/">%s</a></li>' % (x, esc(day_label(x))) for x in reversed(days[:-1]))
    body = digest_html(last) + ('<h2>Попередні дні</h2><ul class="rl">%s</ul>' % older if older else "")
    write(OUT / "golovne" / "index.html", shell("Головне за добу — Добірка Наживо", "Найважливіші події за добу з відкритих українських джерел.", BASE + "golovne/",
          "Головне за добу", "Свіжий випуск: %s. Події, про які писали щонайменше два видання." % day_label(days[-1]), body))
    new_urls.append("golovne/")
    items = []
    for ds in reversed(days[-30:]):
        d = jload(dgdir / (ds + ".json"))
        items.append({"title": "Головне за добу — " + day_label(ds), "link": BASE + "golovne/%s/" % ds, "guid": BASE + "golovne/%s/" % ds, "date": pdate(d["made"]), "cat": "Дайджест",
                      "desc": "".join("%d. %s (%s)" % (n, it["t"], ", ".join(l["s"] for l in it.get("l", []))) + "\n" for n, it in enumerate(d["items"], 1))})
    write(OUT / "feeds" / "golovne.xml", rss("Добірка Наживо — Головне за добу", BASE + "golovne/", "Щоденний дайджест найважливіших подій.", items))

# ---------------- 3. «Стан джерел» ----------------
def age_min(iso):
    try:
        return (NOW - pdate(iso)).total_seconds() / 60
    except Exception:
        return None

def fmt_age(m):
    if m is None:
        return "невідомо"
    if m < 1:
        return "щойно"
    if m < 90:
        return "%d хв тому" % m
    if m < 2880:
        return "%d год тому" % round(m / 60)
    return "%d дн. тому" % round(m / 1440)

rows_src = {}
for i in news.get("items", []):
    s = rows_src.setdefault(i["s"], {"n": 0, "last": None})
    s["n"] += 1
    a = age_min(i["d"])
    if a is not None and (s["last"] is None or a < s["last"]):
        s["last"] = a
configured = sorted({f["source"] for t in cfg.get("topics", []) for f in t.get("feeds", [])})
src_rows, st_json = [], {"generated": NOW.isoformat(timespec="seconds"), "sources": {}, "services": {}}
def level(m, ok, warn):
    return "na" if m is None else "ok" if m <= ok else "warn" if m <= warn else "bad"
for name in sorted(set(configured) | set(rows_src)):
    r = rows_src.get(name)
    lv = "bad" if not r else level(r["last"], 120, 480)
    det = "немає матеріалів за останні 48 год" if not r else "остання новина %s · %d за 48 год" % (fmt_age(r["last"]), r["n"])
    st_json["sources"][name] = {"level": lv, "last_min": None if not r else round(r["last"]) if r["last"] is not None else None, "items": 0 if not r else r["n"]}
    src_rows.append('<tr><td><i class="dot %s"></i>%s</td><td>%s</td></tr>' % (lv, esc(name), esc(det)))
wd, al, mp, air = (jload(OUT / "data" / n) for n in ("widgets.json", "alerts.json", "map.json", "air.json"))
svc = []
svc.append(("Стрічка новин", level(age_min(news.get("updated")), 30, 90), "оновлено " + fmt_age(age_min(news.get("updated")))))
svc.append(("Курс НБУ", "na" if not wd or "rates" not in wd else "ok", "на %s" % wd["rates"]["date"] if wd and "rates" in wd else "немає даних"))
svc.append(("Погода (Open-Meteo)", level(age_min(wd.get("wt")) if wd else None, 120, 360), "оновлено " + fmt_age(age_min(wd.get("wt")) if wd else None)))
svc.append(("Якість повітря", level(age_min(air.get("updated")) if air else None, 120, 360), "оновлено " + fmt_age(age_min(air.get("updated")) if air else None) if air else "ще не налаштовано"))
svc.append(("Повітряні тривоги (alerts.in.ua)", level(age_min(al.get("updated")) if al else None, 30, 120) if al else "na", "оновлено " + fmt_age(age_min(al.get("updated"))) if al else "не налаштовано (немає токена)"))
svc.append(("Карта кордонів", "ok" if mp else "na", "побудовано %s" % mp.get("built", "") if mp else "ще не побудована"))
svc.append(("Архів новин", "ok" if list((OUT / "data" / "archive").glob("*.json")) else "na", "%d днів у архіві" % len(list((OUT / "data" / "archive").glob("*.json")))))
svc.append(("«Головне за добу»", "ok" if days else "na", "останній випуск: %s" % (day_label(days[-1]) if days else "—")))
svc_rows = []
for n, lv, det in svc:
    st_json["services"][n] = {"level": lv, "detail": det}
    svc_rows.append('<tr><td><i class="dot %s"></i>%s</td><td>%s</td></tr>' % (lv, esc(n), esc(det)))
legend = '<p class="lede"><i class="dot ok"></i>працює &nbsp; <i class="dot warn"></i>затримка &nbsp; <i class="dot bad"></i>немає свіжих даних &nbsp; <i class="dot na"></i>не налаштовано</p>'
body = (legend + "<h2>Служби</h2><table class=\"st\">%s</table><h2>Джерела новин</h2><table class=\"st\">%s</table>"
        "<p class=\"lede\">Сторінка оновлюється разом із сайтом. Станом на %s (за київським часом).</p>") % ("".join(svc_rows), "".join(src_rows), NOW_K.strftime("%d.%m.%Y %H:%M"))
write(OUT / "status" / "index.html", shell("Стан джерел і сервісів — Добірка Наживо", "Які джерела новин і сервіси сайту зараз працюють і коли оновлювались.", BASE + "status/",
      "Стан джерел", "Прозорість: що саме живить сайт і чи воно зараз працює.", body))
write(OUT / "data" / "status.json", json.dumps(st_json, ensure_ascii=False))
new_urls.append("status/")

# ---------------- 4. Сторінка /rss/ ----------------
def li(href, name, note=""):
    return '<li><a href="%s">%s</a>%s</li>' % (esc(href), esc(name), (" — " + esc(note)) if note else "")
main_feeds = [li("/feeds/all.xml", "Усі новини")] + [li("/feeds/%s.xml" % t["id"], t["name"]) for t in news.get("topics", [])]
if days:
    main_feeds.append(li("/feeds/golovne.xml", "Головне за добу", "щоденний дайджест"))
body = ('<h2>Теми</h2><ul class="rl">%s</ul><h2>Області</h2><ul class="rl">%s</ul><p class="lede">Скопіюйте адресу потрібної стрічки у вашу RSS-читалку. Це безкоштовно й без реєстрації.</p>') % (
    "".join(main_feeds), "".join(li("/feeds/oblast-%s.xml" % i, n) for i, n in region_feeds))
write(OUT / "rss" / "index.html", shell("RSS-стрічки — Добірка Наживо", "Усі RSS-стрічки сайту: загальна, за темами та за областями.", BASE + "rss/", "RSS-стрічки",
      "Підписуйтесь на новини в улюбленій читалці.", body))
new_urls.append("rss/")

# ---------------- 5. sitemap ----------------
sm = OUT / "sitemap.xml"
if sm.exists():
    s = sm.read_text("utf-8")
    add = "".join("  <url><loc>%s</loc><lastmod>%s</lastmod></url>\n" % (esc(BASE + u), NOW.strftime("%Y-%m-%d")) for u in new_urls if (BASE + u) not in s)
    if add and "</urlset>" in s:
        sm.write_text(s.replace("</urlset>", add + "</urlset>"), "utf-8")
print("Додатки: RSS областей %d, випусків «Головного» %d, джерел у статусі %d, нових адрес у sitemap %d" % (len(region_feeds), len(days), len(src_rows), len(new_urls)))
