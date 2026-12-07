/* Shared helpers for map.html and list.html (IcePulse) */
(function () {
  const API_BASE = "https://icefalls-api.carlos-wydra.workers.dev";

  // Ice classes: one colour scale for map, list and legend
  const CLASSES = [
    { key: "thick", label: "50 cm +", min: 0.5 },
    { key: "good", label: "30–50 cm", min: 0.3 },
    { key: "mid", label: "10–30 cm", min: 0.1 },
    { key: "thin", label: "under 10 cm", min: -Infinity },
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
    const out = { a: NaN, m: NaN, wi: NaN };
    const signed = (b, sign) => Number(b) + (sign === "+" ? 0.25 : sign === "-" ? -0.25 : 0);
    let m = s.match(/(?:^|[^A-Z])WI\s*(\d{1,2})\s*([+\-])?/); if (m) out.wi = signed(m[1], m[2]);
    m = s.match(/(?:^|[^A-Z])M\s*(\d{1,2})\s*([+\-])?/); if (m) out.m = signed(m[1], m[2]);
    m = s.match(/(?:^|[^A-Z])A\s*(\d{1,2})\s*([+\-])?/); if (m) out.a = signed(m[1], m[2]);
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
    r._search = norm([r.name, r.difficulty, r.station_id, "uid " + r.uid].join(" "));
    r._detail = `icefalls/uid_${pad(r.uid)}.html`;
    r._plot = r.plot_url || `plots/uid_${pad(r.uid)}.png`;
    return r;
  }

  function load() {
    return fetch("icefalls_table.json", { cache: "no-store" })
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error("no data"))))
      .then((data) => (Array.isArray(data) ? data : data.rows || []).filter((r) => r && r.uid != null).map(enrich));
  }

  function lastUpdate() {
    return fetch("last_update.json", { cache: "no-store" })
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

  window.IP = { CLASSES, COLORS, cls, cmHtml, esc, norm, num, load, lastUpdate, metaLine, sunHtml, haversineKm, GRADES, ELEV, lastPhoto };
})();
