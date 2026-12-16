/* Shared helpers for map.html and list.html (IcePulse) */
(function () {
  const API_BASE = "https://icefalls-api.carlos-wydra.workers.dev";

  // Ice classes: one colour scale for map, list and legend
  const CLASSES = [
    { key: "thick", label: "50 cm +", min: 0.5 },
    { key: "good", label: "30–50 cm", min: 0.3 },
    { key: "mid", label: "15–30 cm", min: 0.15 },
    { key: "thin", label: "under 15 cm", min: -Infinity },
    { key: "none", label: "not modeled", min: null }
  ];
  const COLORS = { thick: "#0b4d78", good: "#1f86c9", mid: "#6cc0ec", thin: "#bfe3f7", none: "#c2cbd5" };

  const num = (v) => (v === null || v === undefined || v === "" ? NaN : Number(v));
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const pad = (u) => String(u).padStart(3, "0");
  const norm = (s) => String(s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");

  function cls(t) {
    if (!isFinite(t)) return "none";
    for (const c of CLASSES) if (c.min !== null && t >= c.min) return c.key;
    return "thin";
  }
  function cmHtml(t) {
    if (!isFinite(t)) return `<span class="cm c-none">not modeled</span>`;
    return `<span class="cm c-${cls(t)}">${Math.round(t * 100)}<small>cm</small></span>`;
  }

  function parseDifficulty(d) {
    const s = String(d || "").toUpperCase();
    const out = { a: NaN, m: NaN, wi: NaN, r: NaN };
    const signed = (b, sign) => Number(b) + (sign === "+" ? 0.25 : sign === "-" ? -0.25 : 0);
    let m = s.match(/(?:^|[^A-Z])WI\s*(\d{1,2})\s*([+\-])?/); if (m) out.wi = signed(m[1], m[2]);
    m = s.match(/(?:^|[^A-Z])M\s*(\d{1,2})\s*([+\-])?/); if (m) out.m = signed(m[1], m[2]);
    m = s.match(/(?:^|[^A-Z])A\s*(\d{1,2})\s*([+\-])?/); if (m) out.a = signed(m[1], m[2]);
    // standalone rock grades (UIAA 1-12, optional +/-), as in the old list: take the highest
    const re = /(?:^|[^A-Z0-9°])(1[0-2]|[1-9])\s*([+\-])?(?=\b|[^0-9°])/g;
    while ((m = re.exec(s)) !== null) {
      const v = signed(m[1], m[2]);
      if (isFinite(v)) out.r = isFinite(out.r) ? Math.max(out.r, v) : v;
    }
    return out;
  }

  function haversineKm(lat1, lon1, lat2, lon2) {
    const R = 6371, r = (d) => (d * Math.PI) / 180;
    const a = Math.sin(r(lat2 - lat1) / 2) ** 2 + Math.cos(r(lat1)) * Math.cos(r(lat2)) * Math.sin(r(lon2 - lon1) / 2) ** 2;
    return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  }

  function enrich(r) {
    r._t = num(r.thickness_latest_m);
    r._cls = cls(r._t);
    r._e = num(r.elev_m);
    r._sun = num(r.sun_hours_today_h);
    r._lat = num(r.latitude);
    r._lon = num(r.longitude);
    r._g = parseDifficulty(r.difficulty);
    r._name = r.name || `UID ${r.uid}`;
    r._search = norm([r.name, r.route_names, r.difficulty, r.station_id, "uid " + r.uid].join(" "));
    r._detail = `icefalls/uid_${pad(r.uid)}.html`;
    r._plot = r.plot_url || `plots/uid_${pad(r.uid)}.png`;
    return r;
  }

  function load() {
    return fetch("icefalls_table.json", { cache: "no-cache" })
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error("no data"))))
      .then((data) => (Array.isArray(data) ? data : data.rows || []).filter((r) => r && r.uid != null).map(enrich));
  }

  // When a search hits one of the merged routes at a point but not its shown name,
  // return that route's name so lists can show why the point matched ("Route: Easy Day").
  function routeHit(r, q) {
    if (!q || !r.route_names) return "";
    const parts = q.split(/\s+/).filter(Boolean);
    if (!parts.length || parts.every((p) => norm(r.name).includes(p))) return "";
    const names = String(r.route_names).split(" | ");
    const hit = names.find((n) => parts.every((p) => norm(n).includes(p))) || names.find((n) => parts.some((p) => norm(n).includes(p)));
    return hit && norm(hit) !== norm(r.name) ? hit : "";
  }

  function lastUpdate() {
    return fetch("last_update.json", { cache: "no-cache" })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => (d && d.last_update) || "")
      .catch(() => "");
  }

  function metaLine(r, extra) {
    const parts = [
      r.difficulty,
      isFinite(r._e) ? `${Math.round(r._e)} m` : null,
      r.aspect_cardinal ? `${r.aspect_cardinal}-facing` : null
    ];
    return parts.concat(extra || []).filter(Boolean).map(esc).join(" · ");
  }

  function sunHtml(r) {
    if (!isFinite(r._sun)) return "";
    return r._sun > 0.01
      ? `<span title="Direct sun on the route today">☀️ ${r._sun.toFixed(1)} h sun today</span>`
      : `<span title="No direct sun on the route today">🌑 no sun today</span>`;
  }

  // Grade filter used by both pages
  const GRADES = {
    any: () => true,
    wi23: (r) => r._g.wi < 4,
    wi4: (r) => r._g.wi >= 3.75 && r._g.wi < 4.75,
    wi5: (r) => r._g.wi >= 4.75 && r._g.wi < 5.75,
    wi6: (r) => r._g.wi >= 5.75,
    mixed: (r) => isFinite(r._g.m)
  };
  const ELEV = {
    any: () => true,
    lt1500: (r) => r._e < 1500,
    b1520: (r) => r._e >= 1500 && r._e < 2000,
    b2025: (r) => r._e >= 2000 && r._e < 2500,
    gt2500: (r) => r._e >= 2500
  };

  // Latest photo of the running season (same API and cache as the old list)
  const PHOTO_KEY = "icefalls:last_upload_cache:v1";
  const PHOTO_MAX_AGE = 12 * 60 * 60 * 1000;
  let photoCache = {};
  try { photoCache = (JSON.parse(localStorage.getItem(PHOTO_KEY) || "{}").entries) || {}; } catch (_) { photoCache = {}; }
  const queue = []; let active = 0;
  function savePhotos() { try { localStorage.setItem(PHOTO_KEY, JSON.stringify({ entries: photoCache })); } catch (_) {} }
  function fmtDate(ts) { const d = new Date(ts); return `${String(d.getDate()).padStart(2, "0")}.${String(d.getMonth() + 1).padStart(2, "0")}.${d.getFullYear()}`; }
  function lastPhoto(uid) {
    const c = photoCache[String(uid)];
    if (c && Date.now() - c.cached_at < PHOTO_MAX_AGE) return Promise.resolve(c.has_upload ? fmtDate(c.ts) : "");
    return new Promise((resolve) => { queue.push({ uid, resolve }); pump(); });
  }
  function pump() {
    while (active < 4 && queue.length) {
      const job = queue.shift(); active++;
      fetch(`${API_BASE}/api/images?uid=${job.uid}`)
        .then((r) => (r.ok ? r.json() : []))
        .then((all) => {
          const now = new Date();
          const start = `${now.getMonth() >= 9 ? now.getFullYear() : now.getFullYear() - 1}-10-01`;
          const arr = Array.isArray(all) ? all.filter((x) => !x.shot_date || x.shot_date >= start) : [];
          let max = NaN;
          for (const it of arr) {
            for (const k of ["shot_date", "created_at", "uploaded_at"]) {
              const ts = it && it[k] ? new Date(it[k]).getTime() : NaN;
              if (isFinite(ts)) { if (!isFinite(max) || ts > max) max = ts; break; }
            }
          }
          photoCache[String(job.uid)] = { ts: isFinite(max) ? max : 0, has_upload: isFinite(max), cached_at: Date.now() };
          savePhotos();
          job.resolve(isFinite(max) ? fmtDate(max) : "");
        })
        .catch(() => job.resolve(""))
        .finally(() => { active--; pump(); });
    }
  }

  // ---------- Range sliders (shared filter UI) ----------
  function fmtGrade(x) {
    const b = Math.round(x), d = x - b;
    return String(b) + (d > 0.1 ? "+" : d < -0.1 ? "-" : "");
  }
  const RANGES = [
    { key: "ice", label: "Ice today", min: 0, max: 100, step: 5, get: (r) => (isFinite(r._t) ? r._t * 100 : NaN),
      fmt: (v, hi) => (hi && v >= 100 ? "100+ cm" : `${v} cm`) },
    { key: "elev", label: "Elevation", min: 400, max: 4000, step: 50, get: (r) => r._e, fmt: (v) => `${v} m` },
    { key: "sun", label: "Sun today", min: 0, max: 12, step: 0.25, get: (r) => r._sun, fmt: (v) => `${v.toFixed(1)} h` },
    { key: "wi", label: "Water ice (WI)", min: 0.75, max: 7.25, step: 0.25, get: (r) => r._g.wi, fmt: (v) => "WI" + fmtGrade(v) },
    { key: "m", label: "Mixed (M)", min: 0.75, max: 13.25, step: 0.25, get: (r) => r._g.m, fmt: (v) => "M" + fmtGrade(v) },
    { key: "a", label: "Aid (A)", min: 0.75, max: 4.25, step: 0.25, get: (r) => r._g.a, fmt: (v) => "A" + fmtGrade(v) },
    { key: "r", label: "Rock (UIAA)", min: 0.75, max: 12.25, step: 0.25, get: (r) => r._g.r, fmt: (v) => fmtGrade(v) }
  ];

  // Builds the sliders into `host`; calls onChange() whenever a value changes.
  function rangeFilters(host, onChange) {
    const ctl = {};
    host.innerHTML = RANGES.map((d) => `
      <div class="rng" data-key="${d.key}">
        <div class="rng-top"><span class="rng-lbl">${esc(d.label)}</span><span class="rng-val"></span></div>
        <div class="rng-track"><div class="rng-fill"></div>
          <input type="range" class="lo" min="${d.min}" max="${d.max}" step="${d.step}" value="${d.min}" aria-label="${esc(d.label)} minimum"/>
          <input type="range" class="hi" min="${d.min}" max="${d.max}" step="${d.step}" value="${d.max}" aria-label="${esc(d.label)} maximum"/>
        </div>
      </div>`).join("");
    for (const d of RANGES) {
      const el = host.querySelector(`.rng[data-key="${d.key}"]`);
      const lo = el.querySelector(".lo"), hi = el.querySelector(".hi");
      const val = el.querySelector(".rng-val"), fill = el.querySelector(".rng-fill");
      const paint = () => {
        let a = +lo.value, b = +hi.value;
        if (a > b) { if (document.activeElement === lo) { lo.value = b; a = b; } else { hi.value = a; b = a; } }
        const pa = ((a - d.min) / (d.max - d.min)) * 100, pb = ((b - d.min) / (d.max - d.min)) * 100;
        fill.style.left = pa + "%"; fill.style.width = (pb - pa) + "%";
        const act = a > d.min + 1e-9 || b < d.max - 1e-9;
        el.classList.toggle("on", act);
        val.textContent = act ? `${d.fmt(a, false)} – ${d.fmt(b, true)}` : "any";
      };
      lo.addEventListener("input", () => { paint(); onChange(); });
      hi.addEventListener("input", () => { paint(); onChange(); });
      ctl[d.key] = {
        def: d,
        get lo() { return +lo.value; },
        get hi() { return +hi.value; },
        active() { return +lo.value > d.min + 1e-9 || +hi.value < d.max - 1e-9; },
        set(a, b) { lo.value = a == null ? d.min : a; hi.value = b == null ? d.max : b; paint(); },
        reset() { this.set(d.min, d.max); }
      };
      paint();
    }
    return {
      ctl,
      count: () => Object.values(ctl).filter((c) => c.active()).length,
      reset: () => Object.values(ctl).forEach((c) => c.reset()),
      // A route without a value (e.g. no A grade) only drops out once the lower handle
      // is moved up; with the lower handle at the start it is kept. Ice is the exception:
      // routes outside the model area drop out as soon as the ice slider is used.
      pass: (r) => {
        for (const c of Object.values(ctl)) {
          if (!c.active()) continue;
          const v = c.def.get(r);
          if (!isFinite(v)) {
            if (c.def.key === "ice" || c.lo > c.def.min + 1e-9) return false;
            continue;
          }
          if (v < c.lo - 1e-9) return false;
          if (!(c.def.key === "ice" && c.hi >= c.def.max) && v > c.hi + 1e-9) return false;
        }
        return true;
      }
    };
  }

  window.IP = { rangeFilters, RANGES, CLASSES, COLORS, cls, cmHtml, esc, norm, num, load, lastUpdate, metaLine, routeHit, sunHtml, haversineKm, GRADES, ELEV, lastPhoto };
})();
