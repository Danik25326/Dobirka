/* alertmap.js — інтерактивна карта тривог.
   Рух: перетягування, колесо миші, щипок, кнопки +/−/⤢, подвійний клік/тап; тап по області наближає її.
   Деталізація залежить від масштабу: на всю Україну — лише області, ближче — з’являються межі громад.
   Дані: data/map.json (області O, райони R, громади U) і alerts.json (поле map: o — області, r — райони, u — громади, x — без контуру). */
window.ALMAP = (function () {
  "use strict";
  var S = { M: null, ar: 1.5, view: null, evs: [], thr: false, lib: null, svg: null, root: null, nice: null },
    MIN_PX = 48, anim = 0, raf = 0;
  function cl(v, lo, hi) { return hi < lo ? (lo + hi) / 2 : Math.max(lo, Math.min(hi, v)); }
  function full() { var M = S.M, h = M.w / S.ar; return [0, (M.h - h) / 2, M.w, h]; }

  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }

  /* Область вважаємо повністю в тривозі, якщо вона така в даних АБО тривоги охоплюють усі її райони чи ≥90% громад
     (джерело часто віддає «усі райони окремо», а на еталонних картах така область — суцільно червона). Повертає Set id областей. */
  function upgraded(M, AL) {
    var m = (AL && AL.map) || { o: [], r: [], u: [] }, On = new Set(m.o), Ra = new Set(m.r), Ua = new Set(m.u), tot = {}, cov = {}, rt = {}, rc = {};
    M.U.forEach(function (u, j) { var ob = M.R[u[0]].o; tot[ob] = (tot[ob] || 0) + 1; if (Ra.has(u[0]) || Ua.has(j)) cov[ob] = (cov[ob] || 0) + 1; });
    M.R.forEach(function (r, i) { rt[r.o] = (rt[r.o] || 0) + 1; if (Ra.has(i)) rc[r.o] = (rc[r.o] || 0) + 1; });
    M.O.forEach(function (ob) {
      if (On.has(ob.id) || !tot[ob.id]) return;
      if ((cov[ob.id] || 0) / tot[ob.id] >= .9 || (rt[ob.id] && rc[ob.id] === rt[ob.id])) On.add(ob.id);
    });
    return On;
  }

  /* населені пункти (M.P — [назва, x, y, рівень, вага]); якщо їх немає — назви громад. Порядок = пріоритет показу */
  function places(M) {
    if (M._pl) return M._pl;
    var a = M.P && M.P.length ? M.P.slice() : M.U.filter(function (u) { return u[3] != null && u[1]; }).map(function (u) { return [u[1], u[3], u[4], 3, (u[2] || "").length]; });
    a.sort(function (p, q) { return p[3] - q[3] || q[4] - p[4]; });
    return (M._pl = a);
  }
  /* одиниць карти на 1 км (ширина України ≈ 1330 км) — для оцінки руху цілей */
  function kmuOf(M) { var lo = 1e9, hi = -1e9; M.O.forEach(function (o) { lo = Math.min(lo, o.b[0]); hi = Math.max(hi, o.b[2]); }); return (hi - lo) / 1330; }

  /* ---------- розмітка ---------- */
  function html(M, AL, o) {
    o = o || {};
    var m = AL.map || { o: [], r: [], u: [], x: [] }, On = upgraded(M, AL), X = new Set(m.x), Ra = new Set(m.r), Ua = new Set(m.u), part = new Set(), amber = [];
    M.U.forEach(function (u, j) {
      var ob = M.R[u[0]].o; if (On.has(ob)) return;
      if (Ra.has(u[0]) || Ua.has(j)) { amber.push(u[2]); part.add(ob); }
    });
    var nm = o.nm || {}, nice = function (ob) { return (nm[ob.id] || ob.n).replace(/ обл\.$/, "").replace(/^м\. /, ""); };
    var ar = Math.min(M.w / M.h, (window.innerWidth || 1000) < 600 ? 1.15 : 9);
    if (S.M !== M || S.ar !== ar) { S.M = M; S.ar = ar; S.view = full(); }
    S.places = places(M); S.kmu = kmuOf(M);
    S.nice = nice; S.thr = !!o.thr; S.lib = o.thr ? o.thr.lib : null; S.evs = o.thr ? o.thr.evs : [];
    var base = M.O.map(function (ob) {
      var st = On.has(ob.id) ? " on" : (X.has(ob.id) && !part.has(ob.id)) ? " hx" : (part.has(ob.id) ? " pt" : "");
      var t = nice(ob) + (On.has(ob.id) ? ": тривога в області" : (part.has(ob.id) || X.has(ob.id)) ? ": тривога в окремих районах чи громадах" : "");
      return '<path class="mo' + st + '" data-oid="' + ob.id + '" d="' + ob.d + '"><title>' + esc(t) + "</title></path>";
    }).join("");
    var ol = M.O.map(function (ob) { return '<path class="' + (ob.id === o.myReg ? "mine" : "") + '" d="' + ob.d + '"/>'; }).join("");
    var lab = M.O.filter(function (ob) { return ob.c; }).map(function (ob) {
      return '<text class="ml' + (On.has(ob.id) ? " on" : "") + '" data-oid="' + ob.id + '" data-bw="' + (ob.b[2] - ob.b[0]) + '" x="' + ob.c[0] + '" y="' + ob.c[1] + '">' + esc(nice(ob)) + "</text>";
    }).join("");
    var syms = S.lib && S.lib.symbols ? S.lib.symbols() : "";
    var vb = S.view.map(function (n) { return +n.toFixed(2); }).join(" ");
    return '<div class="almap"><div class="mapwrap" style="max-width:calc(78vh*' + S.ar.toFixed(3) + ')">' +
      '<svg class="bmap" viewBox="' + vb + '" style="aspect-ratio:' + S.ar.toFixed(3) + '" data-z="1" role="img" aria-label="Інтерактивна карта областей, районів і громад з активними тривогами">' +
      '<defs><pattern id="hx" width="16" height="16" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="16" height="16" class="hxa"/><line x1="0" y1="0" x2="0" y2="16" class="hxb"/></pattern>' + syms + "</defs>" +
      '<rect class="sea" x="-4000" y="-4000" width="12000" height="12000"/>' +
      '<g class="lands">' + base + '</g><path class="ua" d="' + amber.join("") + '"/><path class="ul" d="' + M._u + '"/><g class="ol">' + ol + "</g>" +
      '<g class="labs">' + lab + '</g><g class="pl"></g><g class="thr"></g></svg>' +
      '<div class="mapctl"><button type="button" data-mz="in" aria-label="Наблизити">+</button><button type="button" data-mz="out" aria-label="Віддалити">−</button><button type="button" data-mz="all" aria-label="Уся Україна">⤢</button></div>' +
      '<div class="maphint" aria-hidden="true">Перетягуйте й масштабуйте карту · тап по області — наблизити</div></div>' +
      '<div class="mlegend"><span><i class="lon"></i>тривога в області</span><span><i class="lam"></i>окремі райони чи громади</span><span><i class="lhx"></i>окремі райони (без точного контуру)</span><span><i class="loff"></i>тривог за даними джерела немає (дані можуть запізнюватися)</span></div>' +
      (S.lib && S.lib.legend ? S.lib.legend() : "") + "</div>";
  }

  /* ---------- вигляд ---------- */
  function fitBox(b, pad) {
    var M = S.M, w = Math.max(b[2] - b[0] + 2 * pad, (b[3] - b[1] + 2 * pad) * S.ar);
    w = clamp(w, M.w / 40, M.w); var h = w / S.ar;
    return [(b[0] + b[2]) / 2 - w / 2, (b[1] + b[3]) / 2 - h / 2, w, h];
  }
  function norm(v) {
    var M = S.M, w = clamp(v[2], M.w / 40, M.w), h = w / S.ar;
    if (w >= M.w - .5) return full();
    var px = .15 * w, py = .15 * h;
    return [cl(v[0], -px, M.w - w + px), cl(v[1], -py, M.h - h + py), w, h];
  }
  function apply() {
    var svg = S.svg; if (!svg) return;
    var v = S.view, rect = svg.getBoundingClientRect(), pw = rect.width || 600, u = v[2] / pw, z = S.M.w / v[2];
    svg.setAttribute("viewBox", v.map(function (n) { return +n.toFixed(2); }).join(" "));
    svg.style.setProperty("--u", u.toFixed(4));
    svg.setAttribute("data-z", z < 2.2 ? "1" : z < 5 ? "2" : "3");
    svg.style.touchAction = z > 1.04 ? "none" : "pan-y";
    S.root.classList.toggle("zoomed", z > 1.04);
    var texts = svg.querySelectorAll("text.ml");
    for (var i = 0; i < texts.length; i++) texts[i].style.display = (+texts[i].getAttribute("data-bw")) / v[2] * pw >= MIN_PX ? "" : "none";
    refresh();
  }
  function refresh() { drawThr(); drawPlaces(); }
  function drawPlaces() {
    var svg = S.svg, g = svg && svg.querySelector("g.pl"); if (!g) return;
    var rect = svg.getBoundingClientRect(), pw = rect.width || 600, ph = rect.height || 400, v = S.view, u = v[2] / pw, z = S.M.w / v[2];
    if (z < 1.6 || !S.places.length) { g.innerHTML = ""; return; }
    var maxN = z < 2.4 ? 32 : z < 4 ? 70 : 140, obs = [], boxes = [], out = [], P = S.places, i, k;
    var oe = svg.querySelectorAll("text.ml, g.thr text.tl, g.thr use.ti");   // що вже зайнято: підписи областей, цілі
    for (i = 0; i < oe.length; i++) {
      if (oe[i].style.display === "none" || oe[i].style.visibility === "hidden") continue;
      var r0 = oe[i].getBoundingClientRect(); obs.push([r0.left - rect.left - 3, r0.top - rect.top - 2, r0.right - rect.left + 3, r0.bottom - rect.top + 2]);
    }
    function free(b) {
      for (var j = 0; j < obs.length; j++) { var q = obs[j]; if (b[0] < q[2] && b[2] > q[0] && b[1] < q[3] && b[3] > q[1]) return false; }
      for (j = 0; j < boxes.length; j++) { q = boxes[j]; if (b[0] < q[2] && b[2] > q[0] && b[1] < q[3] && b[3] > q[1]) return false; }
      return true;
    }
    for (i = 0; i < P.length && boxes.length < maxN; i++) {
      var p = P[i], sx = (p[1] - v[0]) / u, sy = (p[2] - v[1]) / u;
      if (sx < 4 || sy < 8 || sx > pw - 20 || sy > ph - 6) continue;
      var w = p[0].length * 6.1 + 12, b = [sx - 3, sy - 9, sx + w, sy + 7];
      if (b[2] > pw || !free(b)) continue;
      boxes.push(b);
      out.push('<circle class="pd" cx="' + p[1] + '" cy="' + p[2] + '" r="' + (u * (p[3] === 1 ? 2.6 : 1.9)).toFixed(2) + '"/><text class="pn r' + p[3] + '" x="' + (p[1] + u * 5.5).toFixed(1) + '" y="' + (p[2] + u * 3.6).toFixed(1) + '">' + esc(p[0]) + "</text>");
    }
    g.innerHTML = out.join("");
  }
  function drawThr() {
    var g = S.svg && S.svg.querySelector("g.thr"); if (!g) return;
    if (!S.thr || !S.lib || !S.lib.layer) { g.innerHTML = ""; declutter(); return; }
    var rect = S.svg.getBoundingClientRect(), u = S.view[2] / (rect.width || 600);
    g.innerHTML = S.lib.layer(S.evs, u, Date.now(), S.view, S.kmu);
    declutter();
  }
  /* підписи областей, на які накладаються іконки чи підписи цілей, ховаємо — цілі важливіші */
  function declutter() {
    var svg = S.svg; if (!svg) return;
    var ml = svg.querySelectorAll("text.ml"), i, k;
    for (i = 0; i < ml.length; i++) ml[i].style.visibility = "";
    var els = S.thr ? svg.querySelectorAll("g.thr text.tl, g.thr use.ti") : [], tr = [];
    for (i = 0; i < els.length; i++) tr.push(els[i].getBoundingClientRect());
    if (!tr.length) return;
    for (i = 0; i < ml.length; i++) {
      if (ml[i].style.display === "none") continue;
      var r = ml[i].getBoundingClientRect();
      for (k = 0; k < tr.length; k++) { var q = tr[k]; if (r.left < q.right && r.right > q.left && r.top < q.bottom && r.bottom > q.top) { ml[i].style.visibility = "hidden"; break; } }
    }
  }
  function schedule() { if (!raf) raf = requestAnimationFrame(function () { raf = 0; apply(); }); }
  function setView(v) { S.view = norm(v); schedule(); }
  function goTo(t, ms) {
    t = norm(t); cancelAnimationFrame(anim);
    var from = S.view.slice(), t0 = performance.now(); ms = ms == null ? 380 : ms;
    if (ms === 0 || window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches) { S.view = t; apply(); return; }
    (function step(now) {
      var k = clamp((now - t0) / ms, 0, 1), e = k < .5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
      S.view = from.map(function (a, i) { return a + (t[i] - a) * e; }); apply();
      if (k < 1) anim = requestAnimationFrame(step);
    })(t0);
  }
  function zoomAt(fx, fy, f, animate) {
    var v = S.view, M = S.M, w = clamp(v[2] / f, M.w / 40, M.w), h = w / S.ar;
    var t = [v[0] + fx * v[2] - fx * w, v[1] + fy * v[3] - fy * h, w, h];
    if (animate) goTo(t, 220); else setView(t);
  }

  /* ---------- жести ---------- */
  function bind(root) {
    var svg = root && root.querySelector("svg.bmap"); if (!svg || !S.M) { S.svg = null; return; }
    S.svg = svg; S.root = root.querySelector(".almap");
    var P = {}, drag = null, pinch = null, moved = false;
    function frac(e) { var r = svg.getBoundingClientRect(); return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height, r]; }
    svg.addEventListener("pointerdown", function (e) {
      if (e.pointerType === "mouse" && e.button !== 0) return;
      cancelAnimationFrame(anim); P[e.pointerId] = e; moved = false;
      try { svg.setPointerCapture(e.pointerId); } catch (_) {}
      var ids = Object.keys(P);
      if (ids.length === 1) drag = { x: e.clientX, y: e.clientY, v: S.view.slice(), sx: e.clientX, sy: e.clientY };
      else if (ids.length === 2) { var a = P[ids[0]], b = P[ids[1]]; pinch = { d: Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY), v: S.view.slice() }; drag = null; }
    });
    svg.addEventListener("pointermove", function (e) {
      if (!P[e.pointerId]) return;
      P[e.pointerId] = e; var ids = Object.keys(P), r = svg.getBoundingClientRect();
      if (pinch && ids.length >= 2) {
        var a = P[ids[0]], b = P[ids[1]], d = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY) || 1, f = d / (pinch.d || 1);
        var cx = ((a.clientX + b.clientX) / 2 - r.left) / r.width, cy = ((a.clientY + b.clientY) / 2 - r.top) / r.height, v = pinch.v;
        var w = clamp(v[2] / f, S.M.w / 40, S.M.w), h = w / S.ar; moved = true;
        setView([v[0] + cx * v[2] - cx * w, v[1] + cy * v[3] - cy * h, w, h]); return;
      }
      if (drag) {
        var dx = e.clientX - drag.x, dy = e.clientY - drag.y;
        if (!moved && Math.hypot(e.clientX - drag.sx, e.clientY - drag.sy) < 5) return;
        moved = true; S.root.classList.add("grab");
        var k = drag.v[2] / r.width; setView([drag.v[0] - dx * k, drag.v[1] - dy * k, drag.v[2], drag.v[3]]);
      }
    });
    function up(e) {
      if (!P[e.pointerId]) return;
      delete P[e.pointerId]; S.root.classList.remove("grab");
      var ids = Object.keys(P);
      if (ids.length === 1) { var q = P[ids[0]]; drag = { x: q.clientX, y: q.clientY, v: S.view.slice(), sx: q.clientX, sy: q.clientY }; pinch = null; moved = true; return; }
      if (ids.length === 0) {
        var wasTap = !moved && drag && e.type === "pointerup"; drag = null; pinch = null;
        if (wasTap) tap(e);
      }
    }
    svg.addEventListener("pointerup", up); svg.addEventListener("pointercancel", up);
    function tap(e) {
      var t = document.elementFromPoint(e.clientX, e.clientY);
      if (!t || (t.closest && t.closest("g.thr"))) return;
      var p = t.closest && t.closest("[data-oid]"); if (!p) return;
      var ob = S.M.O.find(function (o) { return o.id === p.getAttribute("data-oid"); }); if (!ob) return;
      var tb = fitBox(ob.b, 30), cur = S.view, same = Math.abs(cur[2] - tb[2]) < tb[2] * .08 && Math.abs(cur[0] - tb[0]) < tb[2] * .08;
      goTo(same ? full() : tb);
    }
    svg.addEventListener("wheel", function (e) {
      e.preventDefault(); var f = frac(e);
      zoomAt(f[0], f[1], Math.exp(-e.deltaY * (e.ctrlKey ? .01 : .0018)), false);
    }, { passive: false });
    svg.addEventListener("dblclick", function (e) { var f = frac(e); zoomAt(f[0], f[1], 2, true); });
    root.querySelectorAll("[data-mz]").forEach(function (b) {
      b.addEventListener("click", function () {
        var a = b.getAttribute("data-mz");
        if (a === "all") goTo(full()); else zoomAt(.5, .5, a === "in" ? 1.8 : 1 / 1.8, true);
      });
    });
    apply();
    clearInterval(S.timer);
    S.timer = setInterval(function () {   // «літання»: перераховуємо положення цілей двічі на секунду
      if (!S.svg || !S.svg.isConnected) { clearInterval(S.timer); return; }
      if (!document.hidden && S.thr && S.evs.length) refresh();
    }, 500);
  }

  /* оновлення лише шару цілей без перемальовування всієї карти */
  function live(root) { return !!(root && S.M && root.querySelector("svg.bmap") && S.svg && root.contains(S.svg)); }
  function setThreats(evs, on) { S.evs = evs || []; S.thr = !!on; refresh(); }

  return { html: html, upgraded: upgraded, bind: bind, live: live, setThreats: setThreats, _state: S };
})();
