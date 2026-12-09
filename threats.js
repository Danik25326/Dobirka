/* threats.js — ОРІЄНТОВНИЙ рух повітряних цілей за ТЕКСТОМ повідомлень Повітряних Сил. Це не радар і не реальний час.
   Повідомлення приходять із вашого Cloudflare Worker (worker/threats-worker.js); тут вони розбираються на «тип цілі + місце + напрям»
   і малюються стрілками на карті. Місця шукаємо за назвами громад з data/map.json. Усе про влучання, вибухи й роботу ППО відкидається. */
window.THR_CFG = window.THR_CFG || { url: "https://dobirka-threats.danikrut79.workers.dev/" };   // ← адреса вашого Worker, напр. "https://dobirka-threats.ВАШ-АКАУНТ.workers.dev/"
window.THR = (function () {
  "use strict";
  var WINDOW_MIN = 40, D = 55, L = 62;
  var SENS = /влучан|вибух|пролунав|лунає|лунають|уламк|поцілил|ураж|уразил|пошкодж|загинул|загиб|постражд|поранен|зруйнов|пожеж|прильот|ППО|збит|знищ|знешкодж|подавл|наслідк|атакув|станом на|зафіксован/i;
  var META = {
    uav: { c: "#E8590C", n: "БпЛА (шахеди)", s: "БпЛА" }, jet: { c: "#C2255C", n: "Реактивні БпЛА", s: "Реакт. БпЛА" }, rec: { c: "#5C7080", n: "Розвідувальні БпЛА", s: "Розвід. БпЛА" },
    mis: { c: "#7E3FBF", n: "Ракети", s: "Ракета" }, bal: { c: "#B3123F", n: "Балістика", s: "Балістика" }, kab: { c: "#7A4B2A", n: "КАБ", s: "КАБ" }
  };
  var TYPES = [["kab", /КАБ|ФАБ|авіабомб|керован\S* авіаційн/i], ["bal", /балістик|балістич/i], ["mis", /ракет|крилат|швидкісн\S* ціл/i],
    ["jet", /реактивн/i], ["rec", /розвідувальн/i], ["uav", /БпЛА|БПЛА|дрон|шахед|shahed|Герань|безпілотн/i]];
  var V = { N: [0, -1], S: [0, 1], E: [1, 0], W: [-1, 0], NE: [.707, -.707], NW: [-.707, -.707], SE: [.707, .707], SW: [-.707, .707] };
  var CYR = "А-ЯІЇЄҐа-яіїєґ";
  var TOK = new RegExp("[" + CYR + "][" + CYR + "'’ʼ-]*", "g");
  var WORD = "[" + CYR + "'’-]*";   // «решта слова» (лише літери, без розділових знаків)
  var OBL = [
    ["kharkiv", "харківщин\\S*|харківськ\\S* област\\S*"], ["sumy", "сумщин\\S*|сумськ\\S* област\\S*"], ["chernihiv", "чернігівщин\\S*|чернігівськ\\S* област\\S*"],
    ["kyivska", "київщин\\S*|київськ\\S* област\\S*"], ["poltava", "полтавщин\\S*|полтавськ\\S* област\\S*"], ["dnipro", "дніпропетровщин\\S*|дніпропетровськ\\S* област\\S*"],
    ["zaporizhzhia", "запорізьк\\S* област\\S*"], ["donetsk", "донеччин\\S*|донецьк\\S* област\\S*"], ["luhansk", "луганщин\\S*|луганськ\\S* област\\S*"],
    ["kherson", "херсонщин\\S*|херсонськ\\S* област\\S*"], ["mykolaiv", "миколаївщин\\S*|миколаївськ\\S* област\\S*"], ["odesa", "одещин\\S*|одеськ\\S* област\\S*"],
    ["kirovohrad", "кіровоградщин\\S*|кіровоградськ\\S* област\\S*"], ["cherkasy", "черкащин\\S*|черкаськ\\S* област\\S*"], ["vinnytsia", "вінниччин\\S*|вінницьк\\S* област\\S*"],
    ["zhytomyr", "житомирщин\\S*|житомирськ\\S* област\\S*"], ["rivne", "рівненщин\\S*|рівненськ\\S* област\\S*"], ["volyn", "волин[іьюи]\\S*|волинськ\\S* област\\S*"],
    ["lviv", "львівщин\\S*|львівськ\\S* област\\S*"], ["ternopil", "тернопільщин\\S*|тернопільськ\\S* област\\S*"], ["khmelnytskyi", "хмельниччин\\S*|хмельницьк\\S* област\\S*"],
    ["chernivtsi", "чернівеччин\\S*|буковин\\S*|чернівецьк\\S* област\\S*"], ["zakarpattia", "закарпатт\\S*|закарпатськ\\S* област\\S*"],
    ["ivanofrankivsk", "прикарпатт\\S*|івано-франківщин\\S*|івано-франківськ\\S* област\\S*"]
  ].map(function (a) { return [a[0], new RegExp("(?:^|[^" + CYR + "])(" + a[1].replace(/\\S\*/g, WORD) + ")", "gi")]; });
  var RU = [["брянськ\\S*|брянщин\\S*", "N"], ["курськ\\S*|курщин\\S*", "NE"], ["бєлгородськ\\S*|бєлгород\\S*", "NE"], ["воронезьк\\S*", "E"],
    ["ростовськ\\S*", "E"], ["краснодарськ\\S*", "SE"], ["білорус\\S*", "N"], ["чорного моря|акваторі\\S* чорного", "S"],
    ["азовськ\\S* мор\\S*", "SE"], ["крим\\S*", "S"]].map(function (a) { return [new RegExp("(?:^|[^" + CYR + "])(" + a[0].replace(/\\S\*/g, WORD) + ")", "gi"), a[1]]; });
  var ALIAS = [[/Крив\S+ Р\S+/g, "Криворізька"], [/Біл\S+ Церкв\S+/g, "Білоцерківська"], [/Нов\S+ Каховк\S+/g, "Новокаховська"]];
  var STOP = /^(україн|росі|група|групи|груп|напрям|курс|район|межі|повз|акваторі|територі|ціль|цілі|ударн|розвідувальн|реактивн|ракет|шахед|північ|півден|схід|захід|центр|області|область|кілька|декілька)/i;

  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function pre(t) {   // складені сторони світу -> ASCII-маркери
    return t.replace(/північно[-\s]?східн\S*|північн\S*\s+(?:сходу|сході|схід)/gi, "NE_").replace(/північно[-\s]?західн\S*|північн\S*\s+(?:заходу|заході|захід)/gi, "NW_")
      .replace(/південно[-\s]?східн\S*|південн\S*\s+(?:сходу|сході|схід)/gi, "SE_").replace(/південно[-\s]?західн\S*|південн\S*\s+(?:заходу|заході|захід)/gi, "SW_");
  }
  function side(w) {
    w = (w || "").toLowerCase();
    if (/^(ne|nw|se|sw)_$/.test(w)) return w.slice(0, 2).toUpperCase();
    if (/^півн|^північ/.test(w)) return "N"; if (/^півд/.test(w)) return "S"; if (/^схід|^сход|^східн/.test(w)) return "E"; if (/^захід|^захо|^західн/.test(w)) return "W";
    return null;
  }
  function typeOf(l) { for (var i = 0; i < TYPES.length; i++) if (TYPES[i][1].test(l)) return TYPES[i][0]; return null; }
  function findObl(t) {
    var out = [];
    OBL.forEach(function (o) {
      o[1].lastIndex = 0; var m;
      while ((m = o[1].exec(t))) out.push({ id: o[0], idx: m.index + m[0].length - m[1].length, end: m.index + m[0].length, w: m[1] });
    });
    return out.sort(function (a, b) { return a.idx - b.idx; });
  }
  function findRU(t) {
    var out = [];
    RU.forEach(function (r) { r[0].lastIndex = 0; var m; while ((m = r[0].exec(t))) out.push({ dir: r[1], idx: m.index + m[0].length - m[1].length }); });
    return out.sort(function (a, b) { return a.idx - b.idx; });
  }
  function gazetteer(M) {
    var O = {}, S = [], idx = {};
    M.O.forEach(function (o) { O[o.id] = o; });
    M.U.forEach(function (u) {
      if (u[3] == null) return;
      var stem = u[1].toLowerCase().replace(/(ська|цька|зька|ька)$/, "").replace(/(ий|а)$/, "");
      if (stem.length < 3) return;
      var s = { n: u[1], stem: stem, o: M.R[u[0]].o, c: [u[3], u[4]] };
      S.push(s); var k = stem.slice(0, 3); (idx[k] = idx[k] || []).push(s);
    });
    return { O: O, S: S, idx: idx };
  }
  function findSets(t, obl, G, ctx) {
    var out = [], ctxO = obl.map(function (o) { return o.id; }); if (ctx) ctxO.push(ctx);
    var m; TOK.lastIndex = 0;
    while ((m = TOK.exec(t))) {
      var w = m[0], lw = w.toLowerCase();
      if (w.length < 4 || w[0] !== w[0].toUpperCase() || w === w.toUpperCase() || STOP.test(lw)) continue;
      if (obl.some(function (o) { return m.index >= o.idx && m.index < o.end; })) continue;
      var cand = (G.idx[lw.slice(0, 3)] || []).filter(function (s) {
        var key = s.stem.slice(0, Math.max(4, s.stem.length - 2));
        return s.stem.length < 4 ? (lw.indexOf(s.stem) === 0 && lw.length <= s.stem.length + 2) : (lw.indexOf(key) === 0 && lw.length <= s.stem.length + 5);
      });
      if (!cand.length) continue;
      if (ctxO.length) { var f = cand.filter(function (s) { return ctxO.indexOf(s.o) >= 0; }); if (f.length) cand = f; }
      if (cand.length > 1) { var u = {}; cand.forEach(function (s) { u[s.n + "|" + s.o] = s; }); cand = Object.keys(u).map(function (k) { return u[k]; }); }
      if (cand.length !== 1) continue;
      out.push({ s: cand[0], idx: m.index, w: w });
    }
    return out;
  }
  function before(t, idx) { return t.slice(Math.max(0, idx - 26), idx).toLowerCase(); }
  function roleOf(t, idx, isObl, word) {
    var b = before(t, idx);
    if (!isObl && /,\s*$/.test(b)) return "list";
    if (/(^|\s)(з|із|зі)\s*$/.test(b)) return "from";
    if (/(повз|над|біля|поблизу|районі)\s*$/.test(b)) return "near";
    if (/(напрямку|напрямок|курсом на|курс на|в бік|у бік|до|через)\s*$/.test(b)) return "to";
    if (/(^|\s)на\s*$/.test(b)) { if (!isObl) return "to"; if (/(щину|ччину|ину|ую|ьку)$/i.test(word)) return "to"; return "in"; }
    return isObl ? "in" : "near";
  }
  function part(G, id, dir) {
    var o = G.O[id]; if (!o) return null; var b = o.b, w = b[2] - b[0], h = b[3] - b[1], cx = o.c ? o.c[0] : (b[0] + b[2]) / 2, cy = o.c ? o.c[1] : (b[1] + b[3]) / 2;
    var pts = { N: [cx, b[1] + h * .25], S: [cx, b[1] + h * .75], E: [b[0] + w * .75, cy], W: [b[0] + w * .25, cy], NE: [b[0] + w * .75, b[1] + h * .25], NW: [b[0] + w * .25, b[1] + h * .25], SE: [b[0] + w * .75, b[1] + h * .75], SW: [b[0] + w * .25, b[1] + h * .75] };
    return dir && pts[dir] ? pts[dir] : [cx, cy];
  }
  function unit(a, b) { var dx = b[0] - a[0], dy = b[1] - a[1], l = Math.hypot(dx, dy) || 1; return [dx / l, dy / l]; }
  function neg(v) { return [-v[0], -v[1]]; }
  function buildEvents(line, ty, ctx, G) {
    var t = pre(line), obl = findObl(t), sets = findSets(t, obl, G, ctx), ru = findRU(t);
    if (!obl.length && !sets.length) return [];
    sets.forEach(function (x, i) { x.role = roleOf(t, x.idx, false, x.w); if (x.role === "list") x.role = i && sets[i - 1].role ? sets[i - 1].role : "to"; });
    obl.forEach(function (x) { x.role = roleOf(t, x.idx, true, x.w); });
    var fromM = t.match(/(?:^|\s)(?:з|із|зі)\s+(NE_|NW_|SE_|SW_|півночі|півдня|сходу|заходу)/i), fromDir = fromM ? side(fromM[1]) : null;
    var tr = t.match(/(?:курсом|курс)\s*[–—-]?\s*(NE_|NW_|SE_|SW_|північн\S*|південн\S*|східн\S*|західн\S*)/i)
      || t.match(/(NE_|NW_|SE_|SW_|північним|південним|східним|західним)\s+курсом/i)
      || t.match(/курс\S*\s+на\s+(північ|південь|схід|захід)(?![А-Яа-яІіЇїЄєҐґ])/i);
    var travel = tr ? V[side(tr[1])] : null;
    var toS = sets.filter(function (x) { return x.role === "to"; }), nearS = sets.filter(function (x) { return x.role === "near"; });
    var fromS = sets.filter(function (x) { return x.role === "from"; }), toO = obl.filter(function (x) { return x.role === "to"; });
    var fromO = obl.filter(function (x) { return x.role === "from"; }), inO = obl.filter(function (x) { return x.role === "in"; });
    var pm = t.match(new RegExp("на\\s+(NE_|NW_|SE_|SW_|півночі|півдні|сході|заході|центрі)\\s+(?:від\\s+)?([" + CYR + "'’-]+)", "i"));
    var tm = t.match(new RegExp("на\\s+(північ|південь|схід|захід)\\s+([" + CYR + "'’-]+)", "i"));
    var partDir = pm ? (pm[1].toLowerCase() === "центрі" ? null : side(pm[1])) : null;
    var partObl = pm ? obl.filter(function (o) { return t.slice(o.idx).toLowerCase().indexOf(pm[2].toLowerCase()) === 0; })[0] : null;
    var tgtObl = tm ? obl.filter(function (o) { return t.slice(o.idx).toLowerCase().indexOf(tm[2].toLowerCase()) === 0; })[0] : null;
    var srcPt = fromS[0] ? fromS[0].s.c : (fromO[0] && G.O[fromO[0].id] ? part(G, fromO[0].id) : null);
    var srcVec = !srcPt ? (fromDir ? V[fromDir] : (ru[0] ? V[ru[0].dir] : null)) : null;
    var near = nearS[0] ? nearS[0].s.c : (partObl ? part(G, partObl.id, partDir) : (inO[0] && !tgtObl ? part(G, inO[0].id) : null));
    var targets = [], cap = function (w) { return w ? w.charAt(0).toUpperCase() + w.slice(1) : w; };
    toS.slice(0, 2).forEach(function (x) { targets.push({ c: x.s.c, n: x.w }); });
    if (!targets.length && toO.length && G.O[toO[0].id]) targets.push({ c: part(G, toO[0].id), n: cap(toO[0].w) });
    if (!targets.length && tgtObl) targets.push({ c: part(G, tgtObl.id, side(tm[1])), n: tm[1].toLowerCase() + " " + tm[2] });
    var nearName = nearS[0] ? nearS[0].w : (partObl && pm ? "на " + pm[1].toLowerCase() + " " + pm[2] : (inO[0] && !tgtObl ? cap(inO[0].w) : null));
    var fromName = fromS[0] ? fromS[0].w : (fromO[0] ? cap(fromO[0].w) : null);
    var cm = t.match(/(\d{1,3})\s*[xхХ×]?\s*(?:ударн\S*\s+|розвідувальн\S*\s+|реактивн\S*\s+)?(?:БпЛА|БПЛА|дрон|ракет|КАБ|ФАБ)/i), cnt = cm ? +cm[1] : 0;
    var evs = [];
    function push(p, v, key, T, name) {
      evs.push({ type: ty, p: [Math.round(p[0]), Math.round(p[1])], v: v ? [v[0], v[1]] : null, key: key, tp: T ? [Math.round(T[0]), Math.round(T[1])] : null,
        to: name || null, near: nearName, from: fromName, n: cnt > 1 ? cnt : 0 });
    }
    if (targets.length) {
      targets.forEach(function (TT) {
        var T = TT.c, v = travel, p;
        if (near) { p = near; v = v || unit(near, T); }
        else if (srcPt) { p = [(srcPt[0] + T[0]) / 2, (srcPt[1] + T[1]) / 2]; v = v || unit(srcPt, T); }
        else if (srcVec) { v = v || neg(srcVec); p = [T[0] - v[0] * D, T[1] - v[1] * D]; }
        else { p = T; }
        push(p, v, ty + "|" + Math.round(T[0] / 40) + "," + Math.round(T[1] / 40), T, TT.n);
      });
    } else if (near) {
      var v2 = travel; push(near, v2, ty + "|" + Math.round(near[0] / 40) + "," + Math.round(near[1] / 40), null, null);
    }
    return evs;
  }
  function parse(msgs, M, now) {
    var G = M._g || (M._g = gazetteer(M)), cut = (now || Date.now()) - WINDOW_MIN * 60000, byKey = {};
    (msgs || []).forEach(function (m) {
      var t = Date.parse(m.t); if (!(t > cut)) return;
      var ctx = null;
      String(m.x || "").split(/\n+/).forEach(function (raw) {
        var line = raw.replace(/^[\s\p{Extended_Pictographic}\uFE0F•\-–—*]+/u, "").trim(); if (!line) return;
        var hdr = line.match(/^([^:]{3,40}):\s*$/);
        if (hdr) { var o = findObl(pre(hdr[1])); ctx = o.length ? o[0].id : null; return; }
        if (SENS.test(line)) return;
        var ty = typeOf(line); if (!ty) return;
        ALIAS.forEach(function (a) { line = line.replace(a[0], a[1]); });
        buildEvents(line, ty, ctx, G).forEach(function (e) {
          e.t = t; e.text = line; e.id = m.id;
          if (!byKey[e.key] || byKey[e.key].t <= t) byKey[e.key] = e;
        });
      });
    });
    return Object.keys(byKey).map(function (k) { return byKey[k]; }).sort(function (a, b) { return a.t - b.t; }).slice(-60);
  }
  /* ---- іконки (24×24, ніс угору; колір береться з currentColor) ---- */
  var ICONS = {
    uav: '<path d="M12 1.5 22.5 21.5 12 17.8 1.5 21.5Z"/><path d="M12 6v11.5" class="ic2"/>',
    jet: '<path d="M12 1 14.6 8.5 22.5 16.6V19L14.6 16.8 14 21 16.8 22.6V23.7L12 22.8 7.2 23.7V22.6L10 21 9.4 16.8 1.5 19V16.6L9.4 8.5Z"/>',
    rec: '<path d="M12 2.2 13 8 23 9.6V11.8L13 11.2 12.7 18.6 15.3 20.6V22.2L12 21.4 8.7 22.2V20.6L11.3 18.6 11 11.2 1 11.8V9.6L11 8Z"/>',
    mis: '<path d="M12 .8C13.7 3 14.1 6 14.1 9V16L18.8 20V22.2L14.1 20.4 12.9 23.2H11.1L9.9 20.4 5.2 22.2V20L9.9 16V9C9.9 6 10.3 3 12 .8Z"/>',
    bal: '<path d="M12 .6 14.3 5.8V16L17.4 20.6 14.3 19.6 12 23.4 9.7 19.6 6.6 20.6 9.7 16V5.8Z"/><path d="M9.7 8.5h4.6" class="ic2"/>',
    kab: '<path d="M12 1.2C15.2 1.2 16.8 5 16.8 9.6 16.8 13 15.6 15.6 14.8 16.4H9.2C8.4 15.6 7.2 13 7.2 9.6 7.2 5 8.8 1.2 12 1.2ZM9.2 16.4 6.4 22.8 10 21 12 23.2 14 21 17.6 22.8 14.8 16.4Z"/>'
  };
  function symbols() {
    return Object.keys(ICONS).map(function (k) { return '<symbol id="ti-' + k + '" viewBox="0 0 24 24">' + ICONS[k] + "</symbol>"; }).join("");
  }
  function icon(k) { return '<svg class="lic" viewBox="0 0 24 24" style="color:' + META[k].c + '" aria-hidden="true"><use href="#ti-' + k + '"/></svg>'; }
  var SIDES = ["північ", "північний схід", "схід", "південний схід", "південь", "південний захід", "захід", "північний захід"];
  function compass(v) { var a = (Math.atan2(v[0], -v[1]) * 180 / Math.PI + 360) % 360; return SIDES[Math.round(a / 45) % 8]; }
  function dest(e) { return e.to ? (/^на\s/i.test(e.to) ? e.to : "на " + e.to) : (e.v ? "на " + compass(e.v) : ""); }
  function labelOf(e) {   // повний підпис (підказка при наведенні)
    var s = (e.n ? e.n + "× " : "") + META[e.type].s;
    if (e.near) s += " · " + e.near;
    var d = dest(e); return d ? s + " → " + d : s;
  }
  function shortLabel(e) {   // підпис на карті: лише «куди» (тип показує іконка)
    var c = e.n ? e.n + "× " : "", d = dest(e);
    return d ? c + d : c + (e.near || META[e.type].s);
  }
  function head(x, y, v, h, c) {
    var px = -v[1], py = v[0];
    return '<polygon fill="' + c + '" points="' + (x + v[0] * h).toFixed(1) + "," + (y + v[1] * h).toFixed(1) + " " + (x - v[0] * h * .4 + px * h * .6).toFixed(1) + "," + (y - v[1] * h * .4 + py * h * .6).toFixed(1) + " " + (x - v[0] * h * .4 - px * h * .6).toFixed(1) + "," + (y - v[1] * h * .4 - py * h * .6).toFixed(1) + '"/>';
  }
  /* Орієнтовний рух між оновленнями: від позиції в повідомленні до цілі зі швидкістю типу цілі (км/год).
     Це оцінка, а не радар: після досягнення цілі значок гасне і зникає за 90 с. */
  var SPD = { uav: 160, jet: 550, rec: 130, mis: 800, bal: 2500, kab: 600 };
  function where(e, n, kmu) {
    var x = e.p[0], y = e.p[1];
    if (!kmu) return { x: x, y: y, v: e.v, arr: -1, rem: 0 };
    var sp = SPD[e.type] * kmu / 3600, tr = Math.max(0, (n - e.t) / 1000) * sp;
    if (e.tp) {
      var dx = e.tp[0] - x, dy = e.tp[1] - y, L = Math.hypot(dx, dy);
      if (L < 1) return { x: e.tp[0], y: e.tp[1], v: e.v, arr: -1, rem: 0 };
      var v = [dx / L, dy / L];
      if (tr >= L) return { x: e.tp[0], y: e.tp[1], v: v, arr: (tr - L) / sp, rem: 0 };
      return { x: x + v[0] * tr, y: y + v[1] * tr, v: v, arr: -1, rem: (L - tr) / sp };
    }
    if (e.v) return { x: x + e.v[0] * tr, y: y + e.v[1] * tr, v: e.v, arr: -1, rem: 0 };
    return { x: x, y: y, v: null, arr: -1, rem: 0 };
  }
  /* u — одиниць карти в одному пікселі екрана; іконки й підписи мають сталий розмір на екрані за будь-якого масштабу.
     Підпис ставимо в першому вільному з 4 місць (праворуч, ліворуч, знизу, зверху); якщо вільного немає — не малюємо
     (при наближенні місця вистачить; текст усе одно є в підказці й у списку нижче). */
  var SLOTS = [[15, 4, "start"], [-15, 4, "end"], [0, 27, "middle"], [0, -17, "middle"]];
  function layer(evs, u, now, vb, kmu) {
    var n = now || Date.now(), P = function (k) { return k * u; }, boxes = [], out = [], items = [];
    (evs || []).forEach(function (e) { var w = where(e, n, kmu); if (w.arr <= 90) items.push({ e: e, w: w }); });
    items.sort(function (a, b) { return b.e.t - a.e.t; });
    var ox = vb ? vb[0] : 0, oy = vb ? vb[1] : 0, pw = vb ? vb[2] / u : 1e9, ph = vb ? vb[3] / u : 1e9;
    var dl1 = (-((n % 1000) / 1000)).toFixed(2), dl2 = (-((n % 2000) / 1000)).toFixed(2);   // фаза анімацій від годинника: не «стрибає» при перемальовуванні
    items.forEach(function (it) { it.r = [(it.w.x - ox) / u, (it.w.y - oy) / u]; boxes.push([it.r[0] - 12, it.r[1] - 12, it.r[0] + 12, it.r[1] + 12, it]); });
    function hit(b, self) { return boxes.some(function (q) { return q[4] !== self && b[0] < q[2] && b[2] > q[0] && b[1] < q[3] && b[3] > q[1]; }); }
    items.forEach(function (it) {
      var e = it.e, w = it.w, age = Math.max(0, (n - e.t) / 60000), c = META[e.type].c, x = w.x, y = w.y, g = "", fly = w.arr < 0;
      var op = Math.max(.4, 1 - age / WINDOW_MIN * .6) * (fly ? 1 : Math.max(.2, 1 - w.arr / 90)), v = w.v;
      var ang = v ? Math.round(Math.atan2(v[0], -v[1]) * 180 / Math.PI) : 0;
      if (e.tp) {
        var dx = e.tp[0] - x, dy = e.tp[1] - y, L = Math.hypot(dx, dy) || 1, d = [dx / L, dy / L];
        if (fly && kmu && Math.hypot(x - e.p[0], y - e.p[1]) > P(8))   // пройдений шлях — тонкий «хвіст»
          g += '<line x1="' + e.p[0] + '" y1="' + e.p[1] + '" x2="' + (x - d[0] * P(10)).toFixed(1) + '" y2="' + (y - d[1] * P(10)).toFixed(1) + '" stroke="' + c + '" class="tt"/>';
        if (fly && L > P(20))
          g += '<line x1="' + (x + d[0] * P(13)).toFixed(1) + '" y1="' + (y + d[1] * P(13)).toFixed(1) + '" x2="' + (e.tp[0] - d[0] * P(6)).toFixed(1) + '" y2="' + (e.tp[1] - d[1] * P(6)).toFixed(1) + '" stroke="' + c + '" class="tk" style="animation-delay:' + dl1 + 's"/>';
        g += '<circle cx="' + e.tp[0] + '" cy="' + e.tp[1] + '" r="' + P(5).toFixed(1) + '" class="tg" stroke="' + c + '"/>' + (fly ? head(e.tp[0] - d[0] * P(7), e.tp[1] - d[1] * P(7), d, P(7), c) : "");
      } else if (v) {
        g += '<line x1="' + (x + v[0] * P(13)).toFixed(1) + '" y1="' + (y + v[1] * P(13)).toFixed(1) + '" x2="' + (x + v[0] * P(38)).toFixed(1) + '" y2="' + (y + v[1] * P(38)).toFixed(1) + '" stroke="' + c + '" class="tk s"/>' + head(x + v[0] * P(42), y + v[1] * P(42), v, P(7), c);
      }
      if (fly) g += '<circle cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="' + P(11).toFixed(1) + '" class="tp" stroke="' + c + '" style="animation-delay:' + dl2 + 's"/>';
      var txt = shortLabel(e), tw = txt.length * 6.5 + 6, lab = "";
      for (var i = 0; i < SLOTS.length; i++) {
        var sl = SLOTS[i], bx = sl[2] === "start" ? it.r[0] + sl[0] : sl[2] === "end" ? it.r[0] + sl[0] - tw : it.r[0] - tw / 2, by = it.r[1] + sl[1] - 12, b = [bx, by, bx + tw, by + 16, it];
        if (b[0] < 0 || b[2] > pw || b[1] < 0 || b[3] > ph || hit(b, it)) continue;
        boxes.push(b);
        lab = '<text class="tl" x="' + (x + P(sl[0])).toFixed(1) + '" y="' + (y + P(sl[1])).toFixed(1) + '" text-anchor="' + sl[2] + '">' + esc(txt) + "</text>";
        break;
      }
      var eta = w.rem > 0 ? " · орієнтовно ≈" + Math.max(1, Math.round(w.rem / 60)) + " хв до цілі" : (w.arr >= 0 ? " · ймовірно вже досягла цілі" : "");
      out.push('<g opacity="' + op.toFixed(2) + '"><title>' + esc(labelOf(e) + eta + " — " + e.text) + "</title>" + g +
        '<use href="#ti-' + e.type + '" class="ti" style="color:' + c + '" x="-12" y="-12" width="24" height="24" transform="translate(' + x.toFixed(1) + " " + y.toFixed(1) + ") rotate(" + ang + ") scale(" + (u * .95).toFixed(4) + ')"/>' + lab + "</g>");
    });
    return out.join("");
  }
  function list(evs, now) {
    var seen = {}, rows = evs.slice().reverse().filter(function (e) { if (seen[e.text]) return false; seen[e.text] = 1; return true; }).slice(0, 8);
    return rows.length ? '<ul class="thl">' + rows.map(function (e) {
      return "<li>" + icon(e.type) + '<time>' + new Date(e.t).toLocaleTimeString("uk-UA", { hour: "2-digit", minute: "2-digit" }) + "</time> " + esc(e.text) + "</li>";
    }).join("") + "</ul>" : '<p class="hint">За останні ' + WINDOW_MIN + " хв повідомлень про рух цілей із зазначенням місця немає.</p>";
  }
  function legend() { return '<div class="mlegend tleg">' + Object.keys(META).map(function (k) { return "<span>" + icon(k) + META[k].n + "</span>"; }).join("") + "<span>→ пунктир — куди рухається ціль</span></div>"; }
  return { parse: parse, layer: layer, list: list, legend: legend, symbols: symbols, labelOf: labelOf, META: META, gazetteer: gazetteer, WINDOW_MIN: WINDOW_MIN };
})();
