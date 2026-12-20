/* extras.js — додатки, що НІЧОГО не змінюють у вашому коді: якість повітря, «Мій район / громада», посилання у футері.
   Підключається одним рядком у index.html:  <script src="extras.js" defer></script>
   Працює лише зі статичними файлами сайту (data/air.json, data/map.json, data/alerts.json, data/region/*.json, svitlo.json). */
(function () {
  "use strict";
  var UA = "[А-ЯІЇЄҐа-яіїєґ]";
  function $(id) { return document.getElementById(id); }
  function ls(k) { try { return localStorage.getItem(k) || ""; } catch (e) { return ""; } }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function safe(u) { return /^https?:\/\//.test(u) ? u : "#"; }
  function hm(iso) { return new Date(iso).toLocaleTimeString("uk-UA", { hour: "2-digit", minute: "2-digit" }); }
  function jget(u) { return fetch(u, { cache: "no-store" }).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; }); }
  function curRegion() { var s = $("reg"); return (s && s.value) || ls("dobirka_myreg") || "kyiv"; }

  /* ---------- стилі (додаються самі) ---------- */
  function css() {
    if ($("ex-css")) return;
    var s = document.createElement("style"); s.id = "ex-css";
    s.textContent = ".aq{display:flex;align-items:center;gap:14px}.aqn{min-width:52px;height:52px;border-radius:14px;display:grid;place-items:center;color:#fff;font:800 22px/1 Unbounded,Arial,sans-serif}" +
      ".aq small{display:block;color:var(--muted);font-size:13px;margin-top:3px}" +
      ".mydist{background:var(--surface);border:1px solid var(--line);border-radius:14px;margin-bottom:18px}.mydist summary{cursor:pointer;padding:12px 16px;font-weight:700}" +
      ".mdb{padding:0 16px 14px}.mdb select{border:1px solid var(--line);background:var(--bg);color:var(--ink);border-radius:8px;padding:9px 12px;font:inherit;font-size:15px;max-width:100%;margin:0 8px 8px 0}" +
      ".mdl{padding:9px 12px;border-radius:10px;margin:6px 0;font-size:15px}.mdl.red{background:#C62A25;color:#fff}.mdl.amber{background:#F2B705;color:#2b2200}.mdl.gray{background:var(--bg);color:var(--ink)}" +
      ".mdb h4{margin:14px 0 6px;font-size:15px}.mdb ul{list-style:none;padding:0;margin:0}.mdb li{padding:6px 0;border-bottom:1px solid var(--line);font-size:14px}.mdb li time{color:var(--live);font-weight:700;margin-right:6px}.mdb li small{color:var(--muted)}";
    document.head.appendChild(s);
  }

  /* ---------- якість повітря ---------- */
  var CATS = [[20, "Добра", "#2E9E4F"], [40, "Прийнятна", "#7CB342"], [60, "Помірна", "#D9A400"], [80, "Погана", "#F28C28"], [100, "Дуже погана", "#C62A25"], [1e9, "Надзвичайно погана", "#7B1FA2"]];
  function cat(v) { for (var i = 0; i < CATS.length; i++) if (v <= CATS[i][0]) return CATS[i]; return CATS[CATS.length - 1]; }
  var AQ = null, aqBox = null;
  function renderAir() {
    if (!aqBox) return;
    var c = AQ && AQ.cities && AQ.cities[curRegion()];
    if (!c) { aqBox.innerHTML = ""; aqBox.style.display = "none"; return; }
    var k = cat(c.aqi); aqBox.style.display = "";
    aqBox.innerHTML = '<h2>Якість повітря</h2><div class="aq"><span class="aqn" style="background:' + k[2] + '">' + c.aqi + "</span><div><b>" + k[1] + "</b><small>PM2.5: " + c.pm25 + " · PM10: " + c.pm10 +
      ' мкг/м³</small></div></div><div class="sub">' + esc(c.n) + ". Європейський індекс якості повітря. Дані моделі CAMS, Open-Meteo.com. Орієнтовно.</div>";
  }
  function mountAir() {
    var side = document.querySelector(".side");
    if (!side || $("airwgt")) return;
    aqBox = document.createElement("div"); aqBox.className = "wgt"; aqBox.id = "airwgt";
    var w = $("wgt"); if (w && w.parentNode === side && w.nextSibling) side.insertBefore(aqBox, w.nextSibling); else side.appendChild(aqBox);
    jget("data/air.json").then(function (j) { AQ = j; renderAir(); });
  }

  /* ---------- згадки територій у новинах ---------- */
  var STOP = /^(україн|росі|група|напрям|район|область|територі|центр|нов(?!о)|стар)/i;
  function stemOf(n) { return String(n).toLowerCase().replace(/(ський|цький|зький|ська|цька|зька|ька|ій)$/, "").replace(/(ий|а)$/, ""); }
  function matchKey(n) { var s = stemOf(n); return s.length < 4 ? null : s.slice(0, Math.max(4, s.length - 2)); }
  function mentions(items, names) {
    var keys = names.map(matchKey).filter(Boolean); if (!keys.length) return [];
    var tok = new RegExp(UA + "[А-ЯІЇЄҐа-яіїєґ'’-]*", "g");
    return items.filter(function (it) {
      var txt = it.t + " " + (it.x || ""), m; tok.lastIndex = 0;
      while ((m = tok.exec(txt))) {
        var w = m[0], lw = w.toLowerCase();
        if (w.length < 4 || w[0] !== w[0].toUpperCase() || w === w.toUpperCase() || lw.indexOf("щин") >= 0 || STOP.test(lw)) continue;
        for (var i = 0; i < keys.length; i++) if (lw.indexOf(keys[i]) === 0 && lw.length <= keys[i].length + 8) return true;
      }
      return false;
    });
  }

  /* ---------- стан тривоги для вибраної території ---------- */
  function statusFor(AL, M, o, ri, uj) {
    if (!AL || !AL.updated || Date.now() - Date.parse(AL.updated) > 30 * 6e4) return [{ lvl: "gray", text: "Дані про тривоги тимчасово недоступні." }];
    var m = AL.map || { o: [], r: [], u: [], x: [] }, out = [];
    if ((m.o || []).indexOf(o) >= 0) out.push({ lvl: "red", text: "У вашій області оголошено тривогу (вся область)." });
    else {
      if (ri >= 0 && (m.r || []).indexOf(ri) >= 0) out.push({ lvl: "amber", text: "У вашому районі є тривога." });
      if (uj >= 0 && (m.u || []).indexOf(uj) >= 0) out.push({ lvl: "amber", text: "У вашій громаді є тривога." });
      else if (ri >= 0 && M) {
        var names = (m.u || []).filter(function (j) { return M.U[j] && M.U[j][0] === ri; }).map(function (j) { return M.U[j][1]; });
        if (names.length) out.push({ lvl: "amber", text: "У частині вашого району є тривога (громади: " + names.slice(0, 4).join(", ") + (names.length > 4 ? "…" : "") + ")." });
      }
      if ((m.x || []).indexOf(o) >= 0) out.push({ lvl: "amber", text: "В області є тривога в районах чи громадах, які ми не змогли точно визначити." });
    }
    if (!out.length) out.push({ lvl: "gray", text: "За даними джерела для обраної території активної тривоги немає. Дані оновлюються із затримкою і не гарантують безпеки." });
    return out;
  }

  /* ---------- «Мій район / громада» ---------- */
  var D = { M: null, AL: null, news: null, newsFor: "", sv: null, open: false, sel: { o: "", r: "", h: "" } };
  function loadSel() { try { var v = JSON.parse(ls("dobirka_mydist") || "{}"); return v && typeof v === "object" ? v : {}; } catch (e) { return {}; } }
  function saveSel() { try { localStorage.setItem("dobirka_mydist", JSON.stringify(D.sel)); } catch (e) {} }
  function byName(a, b) { return a[1].localeCompare(b[1], "uk"); }
  function renderD() {
    var b = $("mdb"); if (!b) return;
    var o = ls("dobirka_myreg");
    if (!o) { b.innerHTML = '<p class="hint">Спочатку оберіть область у блоці «Ваш регіон» вгорі сторінки.</p>'; return; }
    if (!D.M) { b.innerHTML = '<p class="hint">Завантажую…</p>'; return; }
    var M = D.M; if (D.sel.o !== o) D.sel = { o: o, r: "", h: "" };
    var ra = []; M.R.forEach(function (r, i) { if (r.o === o) ra.push([i, r.n]); }); ra.sort(byName);
    var ri = -1; ra.forEach(function (x) { if (x[1] === D.sel.r) ri = x[0]; });
    var hs = []; if (ri >= 0) M.U.forEach(function (u, j) { if (u[0] === ri) hs.push([j, u[1]]); }); hs.sort(byName);
    var uj = -1; hs.forEach(function (x) { if (x[1] === D.sel.h) uj = x[0]; });
    var h = '<select id="mdr" aria-label="Район"><option value="">Оберіть район…</option>' + ra.map(function (x) { return '<option value="' + esc(x[1]) + '"' + (x[1] === D.sel.r ? " selected" : "") + ">" + esc(x[1]) + "</option>"; }).join("") + "</select>";
    if (ri >= 0) h += '<select id="mdh" aria-label="Громада"><option value="">Уся територія району</option>' + hs.map(function (x) { return '<option value="' + esc(x[1]) + '"' + (x[1] === D.sel.h ? " selected" : "") + ">" + esc(x[1]) + "</option>"; }).join("") + "</select>";
    if (ri >= 0 || o) {
      var st = statusFor(D.AL, M, o, ri, uj);
      h += st.map(function (s) { return '<div class="mdl ' + s.lvl + '">' + (s.lvl === "red" ? "🔴 " : s.lvl === "amber" ? "🟠 " : "") + esc(s.text) + "</div>"; }).join("");
      if (D.AL && D.AL.updated) h += '<p class="hint">Станом на ' + hm(D.AL.updated) + ". Джерело: alerts.in.ua. Не замінює офіційних сповіщень.</p>";
    }
    if (ri >= 0) {
      var nm = uj >= 0 ? [D.sel.h] : [D.sel.r], ms = D.news ? mentions(D.news, nm).slice(0, 6) : [];
      h += "<h4>Згадки у новинах області</h4>" + (ms.length ? "<ul>" + ms.map(function (it) {
        return '<li><time>' + hm(it.d) + '</time><a href="' + esc(safe(it.u)) + '" target="_blank" rel="noopener noreferrer">' + esc(it.t) + "</a> <small>" + esc(it.s || "") + "</small></li>";
      }).join("") + "</ul>" : '<p class="hint">Свіжих згадок поки немає.</p>');
    }
    var sv = D.sv && D.sv.regions && D.sv.regions[o];
    if (sv) h += '<p>💡 <a href="' + esc(safe(sv.url)) + '" target="_blank" rel="noopener noreferrer">Графік відключень: ' + esc(sv.op) + "</a></p>";
    b.innerHTML = h;
  }
  function loadAL() { return jget("data/alerts.json").then(function (j) { D.AL = j; }); }
  function loadAll() {
    var o = ls("dobirka_myreg");
    var jobs = [loadAL()];
    if (!D.M) jobs.push(jget("data/map.json").then(function (j) { if (j && j.U) D.M = j; }));
    if (!D.sv) jobs.push(jget("svitlo.json").then(function (j) { D.sv = j; }));
    if (o && D.newsFor !== o) jobs.push(jget("data/region/" + o + ".json").then(function (j) { D.news = Array.isArray(j) ? j : []; D.newsFor = o; }));
    renderD();
    Promise.all(jobs).then(renderD);
  }
  function onChange(e) {
    var t = e.target;
    if (t.id === "mdr") { D.sel.r = t.value; D.sel.h = ""; D.sel.o = ls("dobirka_myreg"); saveSel(); renderD(); }
    else if (t.id === "mdh") { D.sel.h = t.value; saveSel(); renderD(); }
  }
  function mountDistrict() {
    if ($("mydist")) return;
    var el = document.createElement("details"); el.id = "mydist"; el.className = "mydist";
    el.innerHTML = '<summary>📍 Мій район / громада</summary><div class="mdb" id="mdb"><p class="hint">Завантажую…</p></div>';
    var anchor = $("regpill") || $("myreg");
    if (anchor && anchor.parentNode) anchor.parentNode.insertBefore(el, anchor.nextSibling);
    else { var sec = document.querySelector("main section"); if (!sec) return; sec.insertBefore(el, sec.firstChild); }
    D.sel = loadSel();
    el.addEventListener("toggle", function () { D.open = el.open; if (el.open) loadAll(); });
    el.addEventListener("change", onChange);
    setInterval(function () { if (D.open && !document.hidden) loadAL().then(renderD); }, 180000);
  }

  /* ---------- посилання у футері ---------- */
  function footer() {
    var f = document.querySelector("footer .wrap"); if (!f || f.querySelector("[data-ex]")) return;
    var d = document.createElement("div"); d.className = "row"; d.setAttribute("data-ex", "1");
    d.innerHTML = '<a href="golovne/">Головне за добу</a><a href="status/">Стан джерел</a><a href="rss/">RSS-стрічки</a>';
    f.insertBefore(d, f.firstChild);
  }

  function init() {
    css(); mountAir(); mountDistrict(); footer();
    var last = curRegion();
    setInterval(function () { var c = curRegion(); if (c !== last) { last = c; renderAir(); } if (D.open) { var o = ls("dobirka_myreg"); if (D.sel.o !== o || D.newsFor !== o) loadAll(); } }, 3000);
  }
  window.EXTRAS = { cat: cat, mentions: mentions, statusFor: statusFor, matchKey: matchKey };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();
