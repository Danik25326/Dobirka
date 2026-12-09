#!/usr/bin/env python3
"""Окремий Telegram-канал «Тривоги»: публікує зведення (текст + схематична карта), коли набір областей з тривогою змінився.
Секрети: TELEGRAM_BOT_TOKEN, TELEGRAM_ALERTS_CHAT_ID (@назва_каналу). Без них скрипт нічого не робить.
Дані беруться з data/alerts.json (його оновлює alerts.py приблизно раз на 10 хв), тому зведення ЗАПІЗНЮЄТЬСЯ і не є
системою оповіщення. Перший запуск лише запам’ятовує поточний стан. TELEGRAM_DRY_RUN=1 — нічого не надсилати."""
import io, json, os, sys, time, html
from pathlib import Path
from datetime import datetime, timezone, timedelta
from urllib.request import Request, urlopen
from urllib.parse import urlencode
try:
    from zoneinfo import ZoneInfo
    KYIV = ZoneInfo("Europe/Kyiv")
except Exception:
    KYIV = timezone(timedelta(hours=2))

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT
TOKEN, CHAT, DRY = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_ALERTS_CHAT_ID"), os.environ.get("TELEGRAM_DRY_RUN")
MIN_GAP_MIN, MAX_AGE_MIN = 8, 30
FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"]
esc = lambda s: html.escape(str(s), quote=False)

def render_map(by_id, tiles, stamp):
    from PIL import Image, ImageDraw, ImageFont
    font = next((f for f in FONTS if Path(f).exists()), None)
    if not font:
        raise RuntimeError("немає шрифту з кирилицею")
    S, G, pad, top = 84, 6, 16, 58
    W, H = tiles["cols"] * S + pad * 2, tiles["rows"] * S + pad * 2 + top + 34
    img = Image.new("RGB", (W, H), (246, 248, 250))
    d = ImageDraw.Draw(img)
    d.text((pad, 14), "Тривоги в Україні · станом на " + stamp, font=ImageFont.truetype(font, 26), fill=(19, 32, 44))
    lab = ImageFont.truetype(font, 22)
    for rid, (c, r, label) in tiles["tiles"].items():
        a = by_id.get(rid)
        fill, line, ink = ((198, 42, 37), (142, 27, 23), (255, 255, 255)) if a and a["whole"] else \
                          ((244, 182, 178), (198, 42, 37), (122, 20, 16)) if a else ((232, 236, 240), (205, 212, 219), (110, 124, 138))
        x, y = pad + c * S, top + pad + r * S
        d.rounded_rectangle([x + G // 2, y + G // 2, x + S - G // 2, y + S - G // 2], radius=12, fill=fill, outline=line, width=2)
        f = lab if d.textlength(label, font=lab) <= S - 18 else ImageFont.truetype(font, 17)
        w = d.textlength(label, font=f)
        d.text((x + (S - w) / 2, y + S / 2 - f.size / 2 - 2), label, font=f, fill=ink)
    d.text((pad, H - 28), "Схематична карта · дані alerts.in.ua · не замінює офіційних сповіщень", font=ImageFont.truetype(font, 15), fill=(110, 124, 138))
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()

def outer_rings(rings):
    """Лишає зовнішні кільця (того ж знаку площі, що й найбільше); «дірки» пропускаємо."""
    def a(r):
        return sum(r[i][0] * r[(i + 1) % len(r)][1] - r[(i + 1) % len(r)][0] * r[i][1] for i in range(len(r)))
    if not rings:
        return []
    sign = 1 if a(max(rings, key=lambda r: abs(a(r)))) > 0 else -1
    return [r for r in rings if a(r) * sign > 0]

def render_detailed(m, st, stamp):
    """Детальна карта (області → райони → громади) з data/map.json; st — поле map з alerts.json."""
    from PIL import Image, ImageDraw, ImageFont
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from maplib import parse_d
    font = next((f for f in FONTS if Path(f).exists()), None)
    if not font:
        raise RuntimeError("немає шрифту з кирилицею")
    MW, top, foot = 1000, 58, 64
    s = MW / m["w"]
    MH = int(m["h"] * s)
    img = Image.new("RGB", (MW, MH + top + foot), (246, 248, 250))
    d = ImageDraw.Draw(img)
    pt = lambda p: (p[0] * s, p[1] * s + top)
    whole, rs, us, xs = set(st.get("o", [])), set(st.get("r", [])), set(st.get("u", [])), set(st.get("x", []))
    RED, AMB, HATCH, BASE = (198, 42, 37), (242, 183, 5), (253, 241, 201), (232, 236, 240)
    amber_oblasts = set()
    for j, u in enumerate(m["U"]):
        ri = u[0]
        if (j in us or ri in rs) and m["R"][ri]["o"] not in whole:
            amber_oblasts.add(m["R"][ri]["o"])
    for o in m["O"]:
        col = RED if o["id"] in whole else HATCH if (o["id"] in xs and o["id"] not in amber_oblasts) else BASE
        for ring in outer_rings(parse_d(o["d"])):
            d.polygon([pt(p) for p in ring], fill=col)
    for j, u in enumerate(m["U"]):
        ri, dd = u[0], u[2]
        if m["R"][ri]["o"] in whole:
            continue
        if j in us or ri in rs:
            for ring in outer_rings(parse_d(dd)):
                d.polygon([pt(p) for p in ring], fill=AMB)
    for u in m["U"]:
        for ring in outer_rings(parse_d(u[2])):
            q = [pt(p) for p in ring]
            d.line(q + [q[0]], fill=(196, 203, 211), width=1)
    for o in m["O"]:
        for ring in outer_rings(parse_d(o["d"])):
            q = [pt(p) for p in ring]
            d.line(q + [q[0]], fill=(70, 82, 96), width=2)
    lab = ImageFont.truetype(font, 15)
    for o in m["O"]:
        if o.get("c") and o["b"][2] - o["b"][0] > 110:
            txt = o["n"].replace(" обл.", "").replace("м. ", "")
            w = d.textlength(txt, font=lab)
            x, y = pt(o["c"])
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                d.text((x - w / 2 + dx, y - 8 + dy), txt, font=lab, fill=(246, 248, 250))
            d.text((x - w / 2, y - 8), txt, font=lab, fill=(19, 32, 44))
    d.text((16, 14), "Тривоги в Україні · станом на " + stamp, font=ImageFont.truetype(font, 28), fill=(19, 32, 44))
    ly = MH + top + 12
    for i, (col, text) in enumerate(((RED, "тривога в області"), (AMB, "окремі райони чи громади"), (HATCH, "окремі райони (без точного контуру)"))):
        x0 = 16 + [0, 215, 470][i]
        d.rectangle([x0, ly, x0 + 16, ly + 16], fill=col, outline=(70, 82, 96))
        d.text((x0 + 24, ly), text, font=ImageFont.truetype(font, 14), fill=(70, 82, 96))
    d.text((16, ly + 28), "Дані: alerts.in.ua · кордони: OCHA COD-AB · не замінює офіційних сповіщень", font=ImageFont.truetype(font, 14), fill=(110, 124, 138))
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()

def api(method, data=None, body=None, headers=None):
    req = Request("https://api.telegram.org/bot%s/%s" % (TOKEN, method), data=body if body is not None else urlencode(data).encode(), headers=headers or {})
    with urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode()).get("ok", False)

def send_photo(png, caption):
    b = "----dobirka%d" % int(time.time())
    body = b"".join(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (b, k, v)).encode()
                    for k, v in (("chat_id", CHAT), ("caption", caption), ("parse_mode", "HTML")))
    body += ('--%s\r\nContent-Disposition: form-data; name="photo"; filename="map.png"\r\nContent-Type: image/png\r\n\r\n' % b).encode() + png + ("\r\n--%s--\r\n" % b).encode()
    return api("sendPhoto", body=body, headers={"Content-Type": "multipart/form-data; boundary=" + b})

def main():
    if not DRY and not (TOKEN and CHAT):
        print("Telegram-тривоги: не налаштовано, пропускаю")
        return
    try:
        al = json.loads((OUT / "data" / "alerts.json").read_text("utf-8"))
        upd = datetime.fromisoformat(al["updated"])
    except Exception:
        print("Telegram-тривоги: немає даних alerts.json")
        return
    if datetime.now(timezone.utc) - upd > timedelta(minutes=MAX_AGE_MIN):
        print("Telegram-тривоги: дані застаріли, не публікую")
        return
    tiles = json.loads((ROOT / "tiles.json").read_text("utf-8"))
    names = {r["id"]: r["name"] for r in al["regions"]}
    now = {r["id"]: ("whole" if r["whole"] else "part") for r in al["regions"]}
    path = OUT / "data" / "alerts_posted.json"
    try:
        st = json.loads(path.read_text("utf-8"))
    except Exception:
        st = None
    if st is None:
        path.write_text(json.dumps({"state": now, "t": datetime.now(timezone.utc).isoformat(timespec="seconds")}), "utf-8")
        print("Telegram-тривоги: перший запуск, запам’ятав стан")
        return
    prev = st.get("state", {})
    if prev == now:
        print("Telegram-тривоги: без змін")
        return
    try:
        if datetime.now(timezone.utc) - datetime.fromisoformat(st["t"]) < timedelta(minutes=MIN_GAP_MIN):
            print("Telegram-тривоги: надто рано для нового повідомлення")
            return
    except Exception:
        pass
    # назви областей: з alerts.json, а для тих, що вже не активні, з tiles/попереднього стану
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import fetch as F
    allnames = {rid: n for rid, n, _ in F.REGIONS}
    nm = lambda i: names.get(i) or allnames.get(i) or i
    stamp = upd.astimezone(KYIV).strftime("%H:%M")
    label = lambda i: nm(i) + (" (окремі райони)" if now.get(i) == "part" else "")
    new = [i for i in now if prev.get(i) != now[i] and not (prev.get(i) == "whole" and now[i] == "part")]
    gone = [i for i in prev if i not in now]
    lines = ["%s <b>Тривоги станом на %s</b>" % ("🔴" if now else "✅", stamp)]
    lines.append("Активні: " + ", ".join(esc(label(i)) for i in sorted(now, key=nm)) if now else "Активних тривог за даними джерела немає.")
    if new:
        lines.append("🆕 З’явились: " + ", ".join(esc(nm(i)) for i in new))
    if gone:
        lines.append("✅ Відбій: " + ", ".join(esc(nm(i)) for i in gone))
    lines.append("<i>Дані оновлюються із затримкою до кількох хвилин і не замінюють офіційних сповіщень. Офіційна мапа: map.ukrainealarm.com</i>")
    text = "\n".join(lines)
    png = None
    mpath = OUT / "data" / "map.json"
    if mpath.exists() and al.get("map") is not None:
        try:
            png = render_detailed(json.loads(mpath.read_text("utf-8")), al["map"], stamp)
        except Exception as e:
            print("Детальну карту не побудовано, пробую схематичну:", e)
    if png is None:
        try:
            png = render_map({i: {"whole": now[i] == "whole"} for i in now}, tiles, stamp)
        except Exception as e:
            print("Карту не побудовано (надсилаю лише текст):", e)
    if DRY:
        print("--- DRY RUN ---\n" + text)
        if png:
            (OUT / "data" / "alerts_map_preview.png").write_bytes(png)
        return
    try:
        ok = send_photo(png, text[:1000]) if png and len(text) <= 1000 else api("sendMessage", {"chat_id": CHAT, "text": text, "parse_mode": "HTML", "disable_web_page_preview": "true"})
    except Exception as e:
        print("ПОМИЛКА Telegram-тривог:", e, file=sys.stderr)
        return
    if ok:
        path.write_text(json.dumps({"state": now, "t": datetime.now(timezone.utc).isoformat(timespec="seconds")}), "utf-8")
        print("Telegram-тривоги: опубліковано")

main()
