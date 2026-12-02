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
