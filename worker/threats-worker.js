/* Cloudflare Worker «dobirka-threats».
   Читає ПУБЛІЧНУ веб-версію каналу Повітряних Сил (https://t.me/s/kpszsu), бере останні повідомлення
   і віддає їх сайту як компактний JSON із дозволом CORS. Нічого не зберігає й не має ключів.
   Відповідь кешується на 30 секунд, тож до Telegram іде не більше ~2 запитів на хвилину, скільки б людей не було на сайті.
   Налаштування: ORIGINS (звідки можна викликати) і CHANNELS (які канали дозволені). */
const CHANNELS = ["kpszsu"];
const ORIGINS = ["https://dobirka.pp.ua", "https://www.dobirka.pp.ua"];
const MAX = 60, TTL = 30;

function decode(s) {
  return s.replace(/&mdash;/g, "—").replace(/&ndash;/g, "–").replace(/&laquo;/g, "«").replace(/&raquo;/g, "»").replace(/&hellip;/g, "…").replace(/&nbsp;/g, " ").replace(/&quot;/g, '"').replace(/&#39;|&apos;/g, "'").replace(/&lt;/g, "<").replace(/&gt;/g, ">")
    .replace(/&#(\d+);/g, (_, n) => String.fromCodePoint(+n)).replace(/&#x([0-9a-f]+);/gi, (_, n) => String.fromCodePoint(parseInt(n, 16)))
    .replace(/&amp;/g, "&");
}

function parse(html) {
  const out = [];
  for (const p of html.split("tgme_widget_message_wrap").slice(1)) {
    const id = (p.match(/data-post="([^"]+)"/) || [])[1];
    const tm = (p.match(/<time[^>]*datetime="([^"]+)"/) || [])[1];
    const m = p.match(/class="tgme_widget_message_text[^"]*"[^>]*>([\s\S]*?)<\/div>/);
    if (!id || !tm || !m) continue;
    let x = m[1].replace(/<br\s*\/?>/gi, "\n").replace(/<[^>]+>/g, "");
    x = decode(x).replace(/[ \t]+/g, " ").replace(/\n{3,}/g, "\n\n").trim();
    if (x) out.push({ id, t: tm, x: x.slice(0, 900) });
  }
  return out.slice(-MAX);
}

export default {
  async fetch(req) {
    const url = new URL(req.url), origin = req.headers.get("Origin") || "";
    const cors = { "Access-Control-Allow-Origin": ORIGINS.includes(origin) ? origin : ORIGINS[0], "Vary": "Origin" };
    if (req.method === "OPTIONS") return new Response(null, { headers: { ...cors, "Access-Control-Allow-Methods": "GET", "Access-Control-Max-Age": "86400" } });
    const ch = url.searchParams.get("c") || CHANNELS[0];
    if (!CHANNELS.includes(ch)) return new Response("bad channel", { status: 400, headers: cors });
    let status = 0, html = "";
    try {
      const r = await fetch("https://t.me/s/" + ch, {
        headers: { "User-Agent": "Mozilla/5.0 (compatible; DobirkaThreats/1.0)", "Accept-Language": "uk" },
        cf: { cacheTtl: TTL, cacheEverything: true },
      });
      status = r.status;
      html = await r.text();
    } catch (e) {
      return new Response(JSON.stringify({ ok: false, error: String(e) }), { status: 502, headers: { ...cors, "Content-Type": "application/json" } });
    }
    const body = { ok: status === 200, status, updated: new Date().toISOString(), messages: parse(html) };
    if (url.searchParams.get("debug")) { body.len = html.length; body.head = html.slice(0, 400); }
    return new Response(JSON.stringify(body), { headers: { ...cors, "Content-Type": "application/json; charset=utf-8", "Cache-Control": "public, max-age=" + TTL } });
  },
};
