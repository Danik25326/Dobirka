#!/usr/bin/env python3
"""Генерує статичні сторінки тем і областей (щоб їх бачив Google), sitemap.xml
та блок «Розділи» у футері index.html. Використання: python scripts/build_pages.py [feeds.json] [папка]"""
import json, os, re, shutil, sys, html as H
from hashlib import sha256
from pathlib import Path
from datetime import datetime, timezone, timedelta

ROOT = Path(__file__).resolve().parent.parent
CFG = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "feeds.json"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT
LIMIT, MIN_REGION = 40, int(os.environ.get("MIN_REGION_ITEMS", "3"))
REGION_MAX, REGION_DAYS, REGION_PAGE = 200, 14, 60
HOME_LIMIT = 30
sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import fetch as F  # беремо звідти визначення областей за заголовком
except Exception:
    F = None
try:
    from zoneinfo import ZoneInfo
    KYIV = ZoneInfo("Europe/Kyiv")
except Exception:
    KYIV = timezone(timedelta(hours=2))

esc = lambda s: H.escape(str(s), quote=True)
ARCH_MAX = 1500
MONTHS = ["січня", "лютого", "березня", "квітня", "травня", "червня", "липня", "серпня", "вересня", "жовтня", "листопада", "грудня"]

def day_label(ds):
    y, m, d = map(int, ds.split("-"))
    return "%d %s %d року" % (d, MONTHS[m - 1], y)

def update_archive(items):
    """Дописує нові заголовки в data/archive/РРРР-ММ-ДД.json (за київським часом). Повертає список днів."""
    adir = OUT / "data" / "archive"
    adir.mkdir(parents=True, exist_ok=True)
    by = {}
    for i in items:
        if i.get("v"):
            continue
        day = datetime.fromisoformat(i["d"]).astimezone(KYIV).strftime("%Y-%m-%d")
        by.setdefault(day, []).append({"t": i["t"], "s": i["s"], "u": i["u"], "d": i["d"], "c": i["c"], "r": i.get("r", [])})
    for day, new in by.items():
        p = adir / (day + ".json")
        try:
            old = json.loads(p.read_text("utf-8"))
        except Exception:
            old = []
        m = {x["u"]: x for x in old}
        for x in new:
            m[x["u"]] = {**m.get(x["u"], {}), **x}
        merged = sorted(m.values(), key=lambda x: x["d"], reverse=True)[:ARCH_MAX]
        if merged != old:
            p.write_text(json.dumps(merged, ensure_ascii=False, separators=(",", ":")), "utf-8")
    return sorted(p.stem for p in adir.glob("*.json"))

def region_lists(news, days):
    """Історія по областях: архів за REGION_DAYS днів + свіжі (багаті) новини з news.json."""
    adir = OUT / "data" / "archive"
    out = {r["id"]: {} for r in news["regions"]}
    for day in sorted(days, reverse=True)[:REGION_DAYS]:
        p = adir / (day + ".json")
        rows = json.loads(p.read_text("utf-8"))
        dirty = False
        for x in rows:
            if "r" not in x:  # старі записи без області: визначаємо за заголовком
                x["r"] = F.regions_of(x["t"], "") if F else []
                dirty = True
            for rid in x["r"]:
                if rid in out:
                    out[rid].setdefault(x["u"], x)
        if dirty:
            p.write_text(json.dumps(rows, ensure_ascii=False, separators=(",", ":")), "utf-8")
    for i in news["items"]:
        if i.get("v"):
            continue
        for rid in i.get("r", []):
            if rid in out:
                out[rid][i["u"]] = i
    return {rid: sorted(m.values(), key=lambda x: x["d"], reverse=True)[:REGION_MAX] for rid, m in out.items()}

def write_region_files(rl):
    d = OUT / "data" / "region"
    d.mkdir(parents=True, exist_ok=True)
    for rid, rows in rl.items():
        out = []
        for x in rows:
            y = {k: x[k] for k in ("t", "s", "u", "d", "x", "i") if x.get(k)}
            y["c"], y["r"] = x.get("c", []), x.get("r", [])
            out.append(y)
        txt = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
        p = d / (rid + ".json")
        if not p.exists() or p.read_text("utf-8") != txt:
            p.write_text(txt, "utf-8")

OUTAGE_RE = re.compile(r"відключен|знеструм|погодинн|електропостач|блекаут|без світла|\bГПВ\b|графік\w* відключ", re.I)

def svitlo_page(news, base, tlinks, rlinks):
    """Сторінка /svitlo/: офіційні посилання на графіки відключень по областях (+ повідомлення ЗМІ окремо)."""
    p = OUT / "svitlo.json"
    if not p.exists():
        return False
    cfg = json.loads(p.read_text("utf-8"))
    names = {r["id"]: r["name"] for r in news["regions"]}
    ABC = "абвгґдеєжзиіїйклмнопрстуфхцчшщьюя"
    uk_key = lambda t: [ABC.find(ch) if ch in ABC else 100 for ch in re.sub(r"^(м\.|АР)\s*", "", t).lower()]
    order = sorted(cfg["regions"], key=lambda k: uk_key(names.get(k, k)))
    rows = "".join('<tr><td>%s</td><td>%s%s</td><td><a href="%s" target="_blank" rel="noopener noreferrer">Відкрити графік →</a></td></tr>' % (
        esc(names.get(k, k)), esc(cfg["regions"][k]["op"]),
        "<small>%s</small>" % esc(cfg["regions"][k]["note"]) if cfg["regions"][k].get("note") else "", esc(cfg["regions"][k]["url"])) for k in order)
    now = datetime.now(timezone.utc)
    msgs = [i for i in news["items"] if not i.get("v") and OUTAGE_RE.search(i["t"])
            and now - datetime.fromisoformat(i["d"]) < timedelta(hours=48)][:25]
    lis = "".join('<li><time datetime="%s">%s</time><a href="%s" target="_blank" rel="noopener noreferrer">%s</a><span>%s</span></li>' % (
        esc(i["d"]), datetime.fromisoformat(i["d"]).astimezone(KYIV).strftime("%d.%m %H:%M"), esc(i["u"]), esc(i["t"]), esc(i["s"])) for i in msgs)
    uk = cfg["ukrenergo"]
    raw = ('<div class="svbox"><b>Загальна ситуація по країні.</b> Які області та на скільки черг підключені до обмежень, оголошує '
           '<a href="%s" target="_blank" rel="noopener noreferrer">Укренерго</a> (<a href="%s" target="_blank" rel="noopener noreferrer">Telegram</a>). '
           'Конкретні години для вашої адреси публікує обленерго вашого регіону.</div>'
           '<div class="tblw"><table class="stbl"><thead><tr><th>Область</th><th>Оператор</th><th>Графік</th></tr></thead><tbody>%s</tbody></table></div>'
           '<p class="lede">Ми не копіюємо графіки з сайтів обленерго: вони змінюються кілька разів на добу, а для частини областей доступні лише в особистому кабінеті чи за номером рахунку. '
           'Посилання актуальні станом на %s; якщо сторінка змінила адресу, напишіть нам.</p>%s') % (
        esc(uk["site"]), esc(uk["telegram"]), rows, esc(cfg.get("checked", "")),
        ('<h2>Повідомлення ЗМІ про відключення</h2><p class="lede">Це новини видань, а не офіційне джерело. Перевіряйте графік на сайті обленерго.</p><ul class="arch">%s</ul>' % lis) if lis else "")
    (OUT / "svitlo").mkdir(parents=True, exist_ok=True)
    (OUT / "svitlo" / "index.html").write_text(page(
        base, base + "svitlo/", "Графіки відключень світла по областях — Добірка Наживо",
        "Офіційні сторінки обленерго з графіками відключень електроенергії по всіх областях України та загальна інформація Укренерго.",
        "Графіки відключень світла", "Куди дивитися свій графік: офіційні сторінки обленерго по областях.", [], tlinks, rlinks, "", "/feeds/all.xml", raw=raw), "utf-8")
    return True

def archive_pages(days, base, tlinks, rlinks):
    archive = OUT / "arhiv"
    archive.mkdir(parents=True, exist_ok=True)
    # A fresh Actions checkout resets mtimes, so use content and navigation to detect changes.
    template = sha256(Path(__file__).read_bytes() + repr((base, tlinks, rlinks, KYIV)).encode("utf-8"))
    counts = {}
    for n, day in enumerate(days):
        before = days[n - 1] if n > 0 else ""
        after = days[n + 1] if n + 1 < len(days) else ""
        source = (OUT / "data" / "archive" / (day + ".json")).read_bytes()
        fingerprint = template.copy()
        fingerprint.update(f"\n{day}\n{before}\n{after}\n".encode("ascii"))
        fingerprint.update(source)
        prefix = f"<!-- archive:{fingerprint.hexdigest()}:".encode("ascii")
        dest = archive / day / "index.html"
        if dest.is_file():
            with dest.open("rb") as existing:
                existing.readline()
                marker = existing.readline().strip()
            if marker.startswith(prefix) and marker.endswith(b" -->"):
                count = marker[len(prefix):-4]
                if count.isdigit():
                    counts[day] = int(count)
                    continue
        rows = json.loads(source)
        counts[day] = len(rows)
        lis = "".join('<li><time datetime="%s">%s</time><a href="%s" target="_blank" rel="noopener noreferrer">%s</a><span>%s</span></li>' % (
            esc(r["d"]), datetime.fromisoformat(r["d"]).astimezone(KYIV).strftime("%H:%M"), esc(r["u"]), esc(r["t"]), esc(r["s"])) for r in rows)
        nav = ['<a href="/arhiv/">Усі дні</a>']
        if before:
            nav.insert(0, '<a href="/arhiv/%s/">← %s</a>' % (before, esc(day_label(before))))
        if after:
            nav.append('<a href="/arhiv/%s/">%s →</a>' % (after, esc(day_label(after))))
        raw = '<p class="lede">%s</p><ul class="arch">%s</ul>' % (" · ".join(nav), lis)
        url = "/arhiv/%s/" % day
        dest.parent.mkdir(parents=True, exist_ok=True)
        html = page(
            base, base + url[1:], "Новини за %s: архів — Добірка Наживо" % day_label(day),
            "Архів заголовків новин України за %s: %d матеріалів з посиланнями на першоджерела." % (day_label(day), len(rows)),
            "Новини за %s" % day_label(day), "", [], tlinks, rlinks, "", "/feeds/all.xml", raw=raw)
        marker = f"{prefix.decode('ascii')}{len(rows)} -->\n"
        write_changed(dest, html.replace("<!DOCTYPE html>\n", "<!DOCTYPE html>\n" + marker, 1))
    for dest in archive.glob("????-??-??/index.html"):
        if dest.parent.name not in counts and re.fullmatch(r"\d{4}-\d{2}-\d{2}", dest.parent.name):
            dest.unlink()
    lis = "".join('<li><a href="/arhiv/%s/">%s</a><span>%d матеріалів</span></li>' % (d, esc(day_label(d)), counts[d]) for d in reversed(days))
    write_changed(archive / "index.html", page(
        base, base + "arhiv/", "Архів новин за днями — Добірка Наживо",
        "Архів заголовків новин України за днями з посиланнями на першоджерела.",
        "Архів новин", "Заголовки з відкритих українських джерел, зібрані за кожен день.", [], tlinks, rlinks, "", "/feeds/all.xml",
        raw='<ul class="arch">%s</ul>' % lis))

def write_changed(path, content):
    if not path.exists() or path.read_text("utf-8") != content:
        path.write_text(content, encoding="utf-8", newline="\n")
DESC_DEFAULT = "Добірка новин з усієї України: заголовки, короткі описи й посилання на першоджерела."

def head(base, title, desc, canon):
    return f'''<!DOCTYPE html>
<html lang="uk">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(canon)}">
<link rel="icon" href="/favicon.ico" sizes="48x48"><link rel="icon" type="image/svg+xml" href="/favicon.svg">
<link rel="icon" type="image/png" sizes="32x32" href="/favicon-32x32.png"><link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png">
<link rel="manifest" href="/site.webmanifest"><meta name="theme-color" content="#13202C">
<meta property="og:type" content="website"><meta property="og:site_name" content="Добірка Наживо"><meta property="og:locale" content="uk_UA">
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{esc(canon)}">
<meta property="og:image" content="{esc(base)}og-image.png"><meta name="twitter:card" content="summary_large_image">
<script type="application/ld+json">{json.dumps({"@context": "https://schema.org", "@type": "CollectionPage", "name": title, "description": desc, "url": canon, "inLanguage": "uk", "isPartOf": {"@type": "WebSite", "name": "Добірка Наживо", "url": base}}, ensure_ascii=False)}</script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Onest:wght@400;500;700&family=Unbounded:wght@600;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/style.css">
<script src="/analytics.js" defer></script>
</head>'''

def chips(links, cur, small=False):
    if not links:
        return ""
    cls = "chips small" if small else "chips"
    rows = "".join('<a class="chip" href="%s"%s>%s</a>' % (u, ' aria-current="page"' if u == cur else "", esc(n)) for u, n in links)
    return '<nav class="%s" aria-label="%s">%s</nav>' % (cls, "Області" if small else "Розділи", rows)

def card(i, *, first=False, heading="h3"):
    d = datetime.fromisoformat(i["d"]).astimezone(KYIV)
    img = '<div class="thumb"><img src="%s" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer"></div>' % esc(i["i"]) if i.get("i") else ""
    cls = (" first" if first else "") + (" hasimg" if i.get("i") else "")
    return ('<a class="card%s" href="%s" target="_blank" rel="noopener noreferrer">%s<div class="meta"><b>%s</b> · <time datetime="%s">%s</time></div>'
            '<%s>%s</%s>%s<div class="meta">Читати на сайті %s →</div></a>') % (
        cls, esc(i["u"]), img, esc(i["s"]), esc(i["d"]), d.strftime("%d.%m.%Y, %H:%M"),
        heading, esc(i["t"]), heading, "<p>%s</p>" % esc(i["x"]) if i.get("x") else "", esc(i["s"]))

def replace_block(html, name, content):
    start, end = f"<!--{name}-->", f"<!--/{name}-->"
    return re.sub(re.escape(start) + r".*?" + re.escape(end),
                  lambda match: f"{start}\n{content}\n{end}", html, flags=re.S)

def home_feed(html, news, tlinks):
    rows = [i for i in news["items"] if not i.get("v")]
    recent = rows[:HOME_LIMIT]
    cards = "\n".join(card(i, first=n == 0, heading="h2") for n, i in enumerate(recent))
    starter = {"items": recent, "topics": news["topics"], "regions": news["regions"],
               "top": news.get("top", []), "hasMore": len(rows) > HOME_LIMIT}
    payload = json.dumps(starter, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    html = replace_block(html, "HOME-FEED", cards)
    html = replace_block(html, "HOME-DATA", f'<script type="application/json" id="home-data">{payload}</script>')
    return replace_block(html, "HOME-TOPICS", "".join(
        f'<a class="chip" href="{esc(url)}">{esc(name)}</a>' for url, name in [("/", "Усі"), *tlinks]))

def page(base, canon, title, desc, h1, lede, items, tlinks, rlinks, cur, rss, raw=None):
    body = f'''
<body>
<header><div class="wrap"><div class="top">
  <a class="logo" href="/" aria-label="Добірка Наживо, на головну"><span class="mark" aria-hidden="true">Д<i></i></span><span class="name">Добірка Наживо<small>Новини з усієї України в одному місці</small></span></a>
  <span class="acts"><a class="ibtn" href="/svitlo/" aria-label="Графіки відключень світла" title="Світло">💡</a><a class="ibtn live" href="/live.html" aria-label="Прямі ефіри" title="Прямі ефіри"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="2"/><path d="M10 8.5v7l6-3.5z" fill="currentColor"/></svg></a><a class="ibtn" href="{rss}" aria-label="RSS-стрічка" title="RSS"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 11a8 8 0 0 1 8 8M5 5a14 14 0 0 1 14 14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/><circle cx="6" cy="18" r="1.8" fill="currentColor"/></svg></a></span>
</div>{chips([("/", "Усі")] + tlinks, cur)}{chips(rlinks, cur, True)}</div></header>
<div class="wrap"><main class="single">
<h1>{esc(h1)}</h1>
<p class="lede">{esc(lede)}</p>
{raw if raw is not None else "".join(card(i) for i in items)}
</main></div>
<footer><div class="wrap"><div class="row"><a href="/">Головна</a><a href="/live.html">Прямі ефіри</a><a href="/svitlo/">Світло</a><a href="/info.html#about">Про нас</a><a href="/info.html#sources">Джерела</a><a href="/info.html#privacy">Політика конфіденційності</a></div>
<div>© Добірка Наживо. Показуємо заголовок, короткий опис і посилання на першоджерело. Усі права на матеріали належать їхнім авторам.</div></div></footer>
<script>document.addEventListener("error",function(e){{var t=e.target;if(t&&t.tagName==="IMG"){{var h=t.closest(".thumb");if(h){{var c=h.closest(".card");if(c)c.classList.remove("hasimg");h.remove()}}}}}},true);</script>
</body>
</html>
'''
    return head(base, title, desc, canon) + body

def main():
    cfg = json.loads(CFG.read_text("utf-8"))
    base = cfg["site"]["url"].rstrip("/") + "/"
    news = json.loads((OUT / "data" / "news.json").read_text("utf-8"))
    items = news["items"]
    topics = []
    for t in news["topics"]:
        sel = [i for i in items if t["id"] in i["c"]][:LIMIT]
        if sel:
            topics.append((t, sel))
    days = update_archive(items)
    rl = region_lists(news, days)
    write_region_files(rl)
    regions = []
    for r in news["regions"]:
        sel = rl.get(r["id"], [])[:REGION_PAGE]
        if len(sel) >= MIN_REGION:
            regions.append((r, sel))
    tlinks = [("/tema/%s/" % t["id"], t["name"]) for t, _ in topics]
    rlinks = [("/oblast/%s/" % r["id"], r["name"]) for r, _ in regions]
    for d in ("tema", "oblast"):
        shutil.rmtree(OUT / d, ignore_errors=True)
        (OUT / d).mkdir(parents=True, exist_ok=True)
    for t, sel in topics:
        url = "/tema/%s/" % t["id"]
        (OUT / "tema" / t["id"]).mkdir(parents=True, exist_ok=True)
        (OUT / "tema" / t["id"] / "index.html").write_text(page(
            base, base + url[1:], "%s: свіжі новини України — Добірка Наживо" % t["name"],
            "Свіжі новини за темою «%s»: заголовки, короткі описи й посилання на першоджерела з відкритих українських джерел." % t["name"],
            "Новини: %s" % t["name"],
            "Остання добірка за темою «%s» із відкритих українських джерел. Сторінка оновлюється автоматично." % t["name"],
            sel, tlinks, rlinks, url, "/feeds/%s.xml" % t["id"]), "utf-8")
    for r, sel in regions:
        url = "/oblast/%s/" % r["id"]
        (OUT / "oblast" / r["id"]).mkdir(parents=True, exist_ok=True)
        (OUT / "oblast" / r["id"] / "index.html").write_text(page(
            base, base + url[1:], "%s: останні новини — Добірка Наживо" % r["name"],
            "Останні новини: %s. Добірка згадок області та її міст у стрічках українських ЗМІ з посиланнями на першоджерела." % r["name"],
            "Новини: %s" % r["name"],
            "Добірка матеріалів, де згадується регіон «%s» або його міста. Визначення автоматичне, тому можливі неточності." % r["name"],
            sel, tlinks, rlinks, url, "/feeds/all.xml"), "utf-8")

    archive_pages(days, base, tlinks, rlinks)
    has_svitlo = svitlo_page(news, base, tlinks, rlinks)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    urls = ["", "live.html", "info.html", "arhiv/"] + (["svitlo/"] if has_svitlo else []) + [u[1:] for u, _ in tlinks + rlinks] + ["arhiv/%s/" % d for d in days]
    (OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
        "".join("  <url><loc>%s</loc><lastmod>%s</lastmod></url>\n" % (esc(base + u), today) for u in urls) + "</urlset>\n", "utf-8")

    block = '<div class="row"><b>Теми:</b> %s</div>' % " ".join('<a href="%s">%s</a>' % (u[1:], esc(n)) for u, n in tlinks)
    if rlinks:
        block += '\n  <div class="row"><b>Області:</b> %s</div>' % " ".join('<a href="%s">%s</a>' % (u[1:], esc(n)) for u, n in rlinks)
    tg = cfg["site"].get("telegram", "")
    block += '\n  <div class="row"><a href="live.html">Прямі ефіри</a> <a href="svitlo/">Графіки відключень</a> <a href="arhiv/">Архів новин</a>%s</div>' % (' <a href="%s" target="_blank" rel="noopener noreferrer">Telegram</a>' % esc(tg) if tg else "")
    idx = OUT / "index.html"
    if idx.exists():
        html = home_feed(idx.read_text("utf-8"), news, tlinks)
        write_changed(idx, replace_block(html, "SECTIONS", "  " + block + "\n  "))
    print("Сторінок: %d тем, %d областей, %d днів архіву" % (len(topics), len(regions), len(days)))

main()
