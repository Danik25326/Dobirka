/* threats.js — ОРІЄНТОВНИЙ рух повітряних цілей за ТЕКСТОМ повідомлень Повітряних Сил. Це не радар і не реальний час.
   Повідомлення приходять із вашого Cloudflare Worker (worker/threats-worker.js); тут вони розбираються на «тип цілі + місце + напрям»
   і малюються стрілками на карті. Місця шукаємо за назвами громад з data/map.json. Усе про влучання, вибухи й роботу ППО відкидається. */
window.THR_CFG = window.THR_CFG || { url: "https://dobirka-threats.danikrut79.workers.dev/" };   // ← адреса вашого Worker, напр. "https://dobirka-threats.ВАШ-АКАУНТ.workers.dev/"
window.THR = (function () {
  "use strict";
  var WINDOW_MIN = 40, D = 55, L = 62;
  var SENS = /влучан|вибух|пролунав|лунає|лунають|уламк|поцілил|ураж|уразил|пошкодж|загинул|загиб|постражд|поранен|зруйнов|пожеж|прильот|ППО|збит|знищ|знешкодж|подавл|наслідк|атакув|станом на|зафіксован/i;
  var META = {
    uav: { c: "#F28C28", n: "БпЛА" }, jet: { c: "#D9480F", n: "Реактивні БпЛА" }, rec: { c: "#6B7C8C", n: "Розвідувальні БпЛА" },
    mis: { c: "#8E24AA", n: "Ракети" }, bal: { c: "#AD1457", n: "Балістика" }, kab: { c: "#5D4037", n: "КАБ" }
  };
  var TYPES = [["kab", /КАБ|ФАБ|авіабомб|керован\S* авіаційн/i], ["bal", /балістич/i], ["mis", /ракет|крилат|швидкісн\S* ціл/i],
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
    var targets = [];
    toS.slice(0, 2).forEach(function (x) { targets.push(x.s.c); });
    if (!targets.length && toO.length && G.O[toO[0].id]) targets.push(part(G, toO[0].id));
    if (!targets.length && tgtObl) targets.push(part(G, tgtObl.id, side(tm[1])));
    var evs = [];
    function push(p, v, key) { evs.push({ type: ty, p: [Math.round(p[0]), Math.round(p[1])], v: v ? [v[0], v[1]] : null, key: key }); }
    if (targets.length) {
      targets.forEach(function (T, i) {
        var v = travel, p;
        if (near) { p = near; v = v || unit(near, T); }
        else if (srcPt) { p = [(srcPt[0] + T[0]) / 2, (srcPt[1] + T[1]) / 2]; v = v || unit(srcPt, T); }
        else if (srcVec) { v = v || neg(srcVec); p = [T[0] - v[0] * D, T[1] - v[1] * D]; }
        else { p = T; }
        push(p, v, ty + "|" + Math.round(T[0] / 40) + "," + Math.round(T[1] / 40));
      });
    } else if (near) {
      var v2 = travel; push(near, v2, ty + "|" + Math.round(near[0] / 40) + "," + Math.round(near[1] / 40));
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
  function layer(evs, k, now) {
    var R = Math.max(5, 22 * k), n = now || Date.now();
    return '<g class="thr">' + evs.map(function (e) {
      var age = Math.max(0, (n - e.t) / 60000), op = Math.max(.35, 1 - age / WINDOW_MIN * .65).toFixed(2), c = META[e.type].c, g = "";
      if (e.v) {
        var x2 = e.p[0] + e.v[0] * L, y2 = e.p[1] + e.v[1] * L, px = -e.v[1], py = e.v[0], h = 11 * Math.max(.7, k);
        g = '<line x1="' + e.p[0] + '" y1="' + e.p[1] + '" x2="' + x2.toFixed(0) + '" y2="' + y2.toFixed(0) + '" stroke="' + c + '" class="ta"/>' +
          '<polygon fill="' + c + '" points="' + (x2 + e.v[0] * h).toFixed(0) + "," + (y2 + e.v[1] * h).toFixed(0) + " " + (x2 + px * h * .55).toFixed(0) + "," + (y2 + py * h * .55).toFixed(0) + " " + (x2 - px * h * .55).toFixed(0) + "," + (y2 - py * h * .55).toFixed(0) + '"/>';
      }
      return '<g opacity="' + op + '"><title>' + esc(META[e.type].n + ": " + e.text) + "</title>" + g + '<circle class="tc" cx="' + e.p[0] + '" cy="' + e.p[1] + '" r="' + R.toFixed(1) + '" fill="' + c + '"/></g>';
    }).join("") + "</g>";
  }
  function list(evs, now) {
    var n = now || Date.now(), seen = {}, rows = evs.slice().reverse().filter(function (e) { if (seen[e.text]) return false; seen[e.text] = 1; return true; }).slice(0, 8);
    return rows.length ? '<ul class="thl">' + rows.map(function (e) {
      return '<li><i style="background:' + META[e.type].c + '"></i><time>' + new Date(e.t).toLocaleTimeString("uk-UA", { hour: "2-digit", minute: "2-digit" }) + "</time> " + esc(e.text) + "</li>";
    }).join("") + "</ul>" : '<p class="hint">За останні ' + WINDOW_MIN + " хв повідомлень про рух цілей із зазначенням місця немає.</p>";
  }
  function legend() { return '<div class="mlegend">' + Object.keys(META).map(function (k) { return '<span><i style="background:' + META[k].c + '"></i>' + META[k].n + "</span>"; }).join("") + "</div>"; }
  return { parse: parse, layer: layer, list: list, legend: legend, META: META, gazetteer: gazetteer, WINDOW_MIN: WINDOW_MIN };
})();
