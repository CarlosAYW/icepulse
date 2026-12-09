/* Detail page of one icefall. Data: window.ICEFALL, window.SUN_SERIES (written by 02_build_list_page.R) */
(function () {
  const D = window.ICEFALL || {};
  const SUN = Array.isArray(window.SUN_SERIES) ? window.SUN_SERIES : [];
  const API_BASE = "https://icefalls-api.carlos-wydra.workers.dev";
  const { esc, cls, COLORS } = window.IP;
  const num = (v) => (v === null || v === undefined || v === "" ? NaN : Number(v));
  const has = (v) => v !== null && v !== undefined && String(v).trim() !== "" && String(v) !== "NA";
  const $ = (id) => document.getElementById(id);

  const t = num(D.thickness_m), c = cls(t), modeled = c !== "none";
  const elev = num(D.elev_m), sunH = num(D.sun_hours_today), lat = num(D.lat), lon = num(D.lon);
  const name = D.name || `UID ${D.uid}`;
  const plot = `../${D.plot}`;

  // ---------- small SVG helpers ----------
  function compass(deg) {
    if (!isFinite(deg)) return "";
    return `<svg viewBox="0 0 40 40" aria-hidden="true">
      <circle cx="20" cy="20" r="18" fill="#f2f6fa" stroke="#c8d3de"/>
      <text x="20" y="9" font-size="7" text-anchor="middle" fill="#6b7a90" font-weight="700">N</text>
      <g transform="rotate(${deg} 20 20)"><path d="M20 6 L25 22 L20 19 L15 22 Z" fill="#0a6aa6"/></g>
      <circle cx="20" cy="20" r="2.2" fill="#0d1b2a"/></svg>`;
  }
  function timeToH(s) { const m = /(\d{1,2}):(\d{2})/.exec(s || ""); return m ? +m[1] + +m[2] / 60 : NaN; }

  // ---------- page ----------
  const tagList = [
    has(D.difficulty) ? `<span class="tag">🧗 <b>${esc(D.difficulty)}</b></span>` : "",
    isFinite(elev) ? `<span class="tag">⛰️ <b>${Math.round(elev)} m</b></span>` : "",
    has(D.aspect) ? `<span class="tag">🧭 ${esc(D.aspect)}</span>` : ""
  ].join("");

  const pos = modeled ? Math.max(0, Math.min(100, t * 100)) : 0;
  const iceCard = modeled
    ? `<div class="icecard${c === "thin" || c === "mid" ? " light" : ""}" style="--c:${COLORS[c]}">
        <div><div class="lab">Estimated ice today</div>
          <div class="val">${Math.round(t * 100)}<small>cm</small></div></div>
        <div><div class="scale"><i style="left:${pos}%"></i></div>
          <div class="scale-l"><span style="left:0">0</span><span style="left:10%">10</span><span style="left:30%">30</span><span style="left:50%">50</span><span style="left:100%">100 cm</span></div></div>
        <div class="sm">${has(D.thickness_time) ? "Model run " + esc(D.thickness_time) : "Daily model run"}</div>
      </div>`
    : `<div class="icecard none"><div class="lab">Estimated ice today</div>
        <div style="font-size:20px;font-weight:800">Not modeled</div>
        <div class="sm">This route lies outside the model area, so there is no ice estimate.</div></div>`;

  const st = has(D.station_id)
    ? `<div class="tile"><div class="k">Weather station</div><div class="v">${esc(has(D.station_name) ? D.station_name : D.station_id)}</div>
        ${has(D.station_credit) ? `<div class="s">Data: ${esc(D.station_credit)}</div>` : has(D.source) ? `<div class="s">Data: ${esc(D.source)}</div>` : ""}
        <div class="s">${isFinite(num(D.dist_km)) ? num(D.dist_km).toFixed(1) + " km away" : ""}${isFinite(num(D.elev_diff_m)) ? ` · route ${Math.abs(Math.round(num(D.elev_diff_m)))} m ${num(D.elev_diff_m) >= 0 ? "higher" : "lower"}` : ""}</div></div>`
    : "";

  const sunTile = `<div class="tile"><div class="k">Sun today</div>
      <div class="v">${isFinite(sunH) ? (sunH > 0.01 ? "☀️ " + sunH.toFixed(1) + " h" : "🌑 none") : "–"}</div>
      <div class="s">${has(D.sun_range) && sunH > 0.01 ? esc(D.sun_range) : "no direct sun on the ice"}</div></div>`;

  const routeRows = [
    ["First ascent", D.first_ascent], ["Length", D.height], ["Approach", D.approach], ["Descent", D.descent], ["Description", D.description]
  ].filter((x) => has(x[1]));
  // Route texts are taken from the topo source: name it next to them.
  const routeSrc = (function () {
    if (!has(D.topo_url)) return "";
    let host = "";
    try { host = new URL(D.topo_url).hostname.replace(/^www\./, ""); } catch (e) { return ""; }
    return `<p class="sub" style="margin-top:10px">Route information: <a href="${esc(D.topo_url)}" target="_blank" rel="noopener">${esc(host)}</a></p>`;
  })();

  // How the wall angle for the sun was found (data/derived/icefall_structure, see diagram_uid.R)
  const wallTxt = (function () {
    const w = D.wall || {};
    const dem = String(w.dem || ""), res = num(w.res_m);
    const demTxt = /BEV_ALS|DOM_Oetztal/.test(dem) ? `a ${isFinite(res) && res <= 1 ? res + " m" : "high-resolution"} laser-scan terrain model`
      : /eudem/i.test(dem) ? "a coarse 25 m terrain model"
      : dem ? `a ${isFinite(res) ? res + " m" : ""} terrain model` : "";
    const mean = num(w.slope_mean), p90 = num(w.slope_p90);
    const seed = isFinite(mean) && isFinite(p90) ? 0.35 * mean + 0.65 * p90 : isFinite(p90) ? p90 : isFinite(mean) ? mean : NaN;
    const tilt = isFinite(seed) ? Math.round(Math.min(85, Math.max(45, seed))) : NaN;
    if (w.status === "ok") return `Wall angle for the sun: about <b>${tilt}°</b>, from the route line traced in ${esc(demTxt)}.`;
    if (w.status === "fallback" && isFinite(tilt)) return `Wall angle for the sun: about <b>${tilt}°</b>, estimated from the slope around the icefall${demTxt ? " in " + esc(demTxt) : ""} – the route line itself could not be traced, so the sun may be less exact here.`;
    if (w.status === "fallback") return "The wall could not be found in the terrain model, so a typical angle of 65° is assumed – the sun may be less exact here.";
    return "";
  })();

  const merged = Array.isArray(D.merged_routes) ? D.merged_routes : [];
  const routesHtml = merged.length ? `<section class="card sec"><h2>Routes at this icefall</h2><ul class="routes">${
    [{ uid: D.uid, name: D.route_name || D.name, difficulty: D.difficulty, topo_url: D.topo_url }].concat(merged).map((r) =>
      `<li>${has(r.topo_url) ? `<a href="${esc(r.topo_url)}" target="_blank" rel="noopener">${esc(r.name || "UID " + r.uid)} ↗</a>` : esc(r.name || "UID " + r.uid)}${has(r.difficulty) ? ` <span class="rdiff">${esc(r.difficulty)}</span>` : ""}</li>`
    ).join("")}</ul></section>` : "";

  $("app").innerHTML = `
    <nav class="crumbs"><a href="../index.html">Home</a>›<a href="../list.html">All icefalls</a>›<a href="../map.html?uid=${D.uid}">Map</a>›<span>UID ${esc(D.uid_pad)}</span></nav>
    <div class="dp-head">
      <div class="dp-title">
        <h1>${esc(name)}</h1>
        <div class="tags">${tagList}</div>
        <div class="dp-actions">
          <a class="btn solid" href="../map.html?uid=${D.uid}">🗺️ Show on map</a>
          ${has(D.topo_url) ? `<a class="btn" href="${esc(D.topo_url)}" target="_blank" rel="noopener">Topo ↗</a>` : ""}
          <a class="btn" href="#photos">📷 Photos &amp; upload</a>
        </div>
        <div class="note"><span>⚠️</span><span>Potential ice, calculated from weather data – assumes a spring or stream feeds the icefall all winter. Not a safety rating. <a href="../index.html#limits">Limits of the model</a></span></div>
      </div>
      ${iceCard}
    </div>

    <div class="tiles">
      <div class="tile"><div class="k">Elevation</div><div class="v">${isFinite(elev) ? Math.round(elev) + " m" : "–"}</div><div class="s">above sea level</div></div>
      <div class="tile"><div class="k">Aspect</div><div class="row">${compass(num(D.aspect_deg))}<div class="v">${has(D.aspect_cardinal) ? esc(D.aspect_cardinal) : "–"}</div></div></div>
      ${sunTile}
      <div class="tile"><div class="k">Grade</div><div class="v">${has(D.difficulty) ? esc(D.difficulty) : "–"}</div></div>
      ${st || `<div class="tile"><div class="k">Weather station</div><div class="v">–</div></div>`}
    </div>

    ${modeled ? `<section class="card sec">
      <h2>Ice thickness this season</h2>
      <p class="sub">Modeled every 10 minutes since 1 October. Rising = growing, falling = melting, right end = today.</p>
      <div class="ice-range" role="group" aria-label="Time range">
        <button type="button" class="btn" data-days="0" aria-pressed="true">Whole season</button>
        <button type="button" class="btn" data-days="30" aria-pressed="false">Last 30 days</button>
        <button type="button" class="btn" data-days="7" aria-pressed="false">Last 7 days</button>
      </div>
      <figure class="icefig">
        <div class="icechart" id="icechart"><div class="hint">Loading chart …</div></div>
        <figcaption>
          <p class="hint" id="icehint" aria-live="polite"></p>
          <p class="icesum" id="icesum"></p>
        </figcaption>
      </figure>
      <details class="icetable" id="icetable" hidden>
        <summary>Show values as a table</summary>
        <div class="tblwrap"></div>
      </details>
      <p class="small icedl" id="icedl"></p>
    </section>` : ""}

    <div class="two">
      <section class="card">
        <h2>Sun on the ice</h2>
        <p class="sub">Direct sun after the shading by the surrounding terrain.</p>
        <div id="daybar"></div>
        <div class="sunchart" id="sunchart"></div>
        <div class="hint" id="sunhint" aria-live="polite"></div>
        ${wallTxt ? `<p class="small wallnote">${wallTxt}</p>` : ""}
      </section>
      <section class="card">
        <h2>Location</h2>
        <p class="sub">${isFinite(lat) ? `${lat.toFixed(5)}, ${lon.toFixed(5)}` : "No coordinates available."}</p>
        <div id="dmap"></div>
        <div class="coords">
          <span>${isFinite(elev) ? Math.round(elev) + " m" : ""}</span>
          <span class="btns">
            ${isFinite(lat) ? `<a class="btn" href="https://www.google.com/maps/search/?api=1&query=${lat},${lon}" target="_blank" rel="noopener">Google Maps ↗</a>
            <button class="btn" id="copyc" type="button">Copy coordinates</button>` : ""}
          </span>
        </div>
      </section>
    </div>

    ${routesHtml}

    ${routeRows.length ? `<section class="card sec"><h2>Route</h2><div class="kv" style="margin-top:10px">
      ${routeRows.map(([k, v]) => `<div class="k">${esc(k)}</div><div>${esc(v)}</div>`).join("")}</div>
      ${routeSrc}</section>` : ""}

    <section class="card sec" id="photos">
      <h2>Photos this season</h2>
      <p class="sub" id="imgStatus">Loading …</p>
      <div class="gallery" id="gallery"></div>
      <div class="upl">
        <h2 style="font-size:16px">Share the current conditions</h2>
        <div class="rowf">
          <span class="small">Ice condition</span>
          <span class="seg" id="ratingSeg">
            <button type="button" data-v="3" class="on">good</button><button type="button" data-v="2">marginal</button><button type="button" data-v="1">poor</button>
          </span>
          <span class="small">Date</span>
          <input class="field" id="shotDate" type="date"/>
        </div>
        <textarea id="comment" rows="2" placeholder="Comment (optional): ice state, conditions, hazards …"></textarea>
        <label class="drop" id="drop" for="file">📷 <b>Choose photos</b> or drop them here<br/><span class="small" id="fileStatus">No files selected</span></label>
        <input id="file" type="file" accept="image/*" multiple hidden/>
        <label class="small" style="display:flex;gap:8px;align-items:flex-start;margin:4px 0"><input type="checkbox" id="consent" style="margin-top:3px"/><span>I agree that my photos, date, rating and comment are stored and shown publicly on this website and used to improve the model (<a href="../privacy.html" target="_blank" rel="noopener">privacy policy</a>). I own the rights to the photos. I can withdraw my consent at any time by e-mail.</span></label>
        <div class="rowf"><button class="btn solid" id="btnUpload" type="button">Upload</button><span class="small" id="upStatus"></span></div>
        <div class="small">Uploads are public. Please do not show recognisable people, licence plates or other personal data.</div>
      </div>
    </section>`;

  document.title = `${name} – IcePulse`;

  // ---------- ice thickness: interactive chart from plots/uid_XXX.json ----------
  // The JSON is written by diagram_uid.R. If it is missing, the PNG is shown instead.
  if (modeled) (async function iceChart() {
    const box = $("icechart"), hint = $("icehint"), sumEl = $("icesum");
    const seriesUrl = plot.replace(/\.png$/i, ".json");
    const TZ = "Europe/Vienna";
    const fDay = new Intl.DateTimeFormat("en-GB", { timeZone: TZ, day: "numeric", month: "long" });
    const fDayShort = new Intl.DateTimeFormat("en-GB", { timeZone: TZ, weekday: "short", day: "numeric", month: "short" });
    const fTime = new Intl.DateTimeFormat("en-GB", { timeZone: TZ, hour: "2-digit", minute: "2-digit" });
    const fMonth = new Intl.DateTimeFormat("en-GB", { timeZone: TZ, month: "short" });
    const fKey = new Intl.DateTimeFormat("en-CA", { timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit" });
    const fWd = new Intl.DateTimeFormat("en-GB", { timeZone: TZ, weekday: "short" });
    const cmTxt = (v) => (v < 0.5 ? "no ice" : `${Math.round(v)} cm`);

    function fallback() {
      box.innerHTML = `<a class="chartimg" href="${esc(plot)}" target="_blank" rel="noopener" title="Open full size"><img src="${esc(plot)}" alt="Modeled ice thickness of ${esc(name)} this season. Today: ${modeled ? Math.round(t * 100) + " cm" : "not modeled"}."/></a>`;
      document.querySelector(".ice-range").hidden = true;
      $("icedl").innerHTML = "";
    }

    let S;
    try {
      const r = await fetch(seriesUrl, { cache: "no-cache" });
      if (!r.ok) throw new Error(r.status);
      S = await r.json();
    } catch (e) { fallback(); return; }
    const t0 = Date.parse(S.start), step = (Number(S.step_h) || 1) * 3600e3;
    let pts = (Array.isArray(S.cm) ? S.cm : []).map((v, i) => ({ t: t0 + i * step, v: v === null ? NaN : Number(v) }));
    const lastT = Date.parse(S.last_time), lastV = num(S.last_cm);
    if (isFinite(lastT) && isFinite(lastV) && (!pts.length || lastT > pts[pts.length - 1].t)) pts.push({ t: lastT, v: lastV });
    pts = pts.filter((p) => isFinite(p.t) && isFinite(p.v));
    if (pts.length < 2) { fallback(); return; }
    const TH = num(S.threshold_cm) || 15;

    // ---- text alternative: summary sentence ----
    const last = pts[pts.length - 1];
    const peak = pts.reduce((a, b) => (b.v > a.v ? b : a));
    const weekAgo = pts.find((p) => p.t >= last.t - 7 * 864e5);
    const d7 = weekAgo ? last.v - weekAgo.v : NaN;
    let since = -1;
    for (let i = pts.length - 1; i >= 0 && pts[i].v >= TH; i--) since = i;
    const days = new Map();
    pts.forEach((p) => {
      const k = fKey.format(p.t);
      const d = days.get(k) || { t: p.t, min: Infinity, max: -Infinity };
      d.min = Math.min(d.min, p.v); d.max = Math.max(d.max, p.v); days.set(k, d);
    });
    const dayList = [...days.values()];
    const daysAbove = dayList.filter((d) => d.max >= TH).length;
    const parts = [`Latest model value (${fDay.format(last.t)}, ${fTime.format(last.t)}): <b>${cmTxt(last.v)}</b>.`];
    if (peak.v >= 0.5) parts.push(`Highest this season: ${cmTxt(peak.v)} on ${fDay.format(peak.t)}.`);
    if (isFinite(d7)) parts.push(Math.abs(d7) < 1 ? "About unchanged over the last 7 days." : `${d7 > 0 ? "Grown" : "Melted"} by ${Math.abs(Math.round(d7))} cm over the last 7 days.`);
    if (since === 0) parts.push(`Above ${TH} cm since the start of the model run.`);
    else if (since > 0) parts.push(`Above ${TH} cm since ${fDay.format(pts[since].t)}.`);
    else parts.push(daysAbove ? `Currently below ${TH} cm; above it on ${daysAbove} day${daysAbove > 1 ? "s" : ""} this season.` : `Not yet above ${TH} cm this season.`);
    sumEl.innerHTML = parts.join(" ");

    // ---- text alternative: daily table (newest first) ----
    const tbl = $("icetable");
    tbl.querySelector(".tblwrap").innerHTML = `<table>
      <caption>Modeled ice thickness per day, ${esc(name)} (cm)</caption>
      <thead><tr><th scope="col">Date</th><th scope="col">Lowest</th><th scope="col">Highest</th></tr></thead>
      <tbody>${dayList.slice().reverse().map((d) => `<tr><th scope="row">${esc(fDayShort.format(d.t))}</th><td>${Math.round(d.min)}</td><td>${Math.round(d.max)}</td></tr>`).join("")}</tbody></table>`;
    tbl.hidden = false;
    $("icedl").innerHTML = `Data: <a href="${esc(seriesUrl)}" download>hourly values (JSON)</a> · <a href="${esc(plot)}" target="_blank" rel="noopener">chart as image (PNG)</a>`;

    // ---- SVG chart ----
    // Chart is drawn at the box's real pixel width, so text stays readable on phones.
    let W = 900, Hh = 300;
    const m = { l: 42, r: 14, t: 26, b: 30 };
    const KEYHINT = "Hover or tap the chart, or focus it and use the arrow keys (Shift = one week).";
    let view = pts, x, y, idx = -1, svg;

    function draw() {
      W = Math.round(Math.max(320, Math.min(1000, box.clientWidth - 8 || 900)));
      Hh = W < 600 ? 250 : 300;
      const ta = view[0].t, tb = view[view.length - 1].t;
      const maxV = Math.max(TH + 5, ...view.map((p) => p.v));
      const stepV = maxV > 120 ? 40 : maxV > 60 ? 20 : maxV > 30 ? 10 : 5;
      const top = Math.ceil((maxV * 1.08) / stepV) * stepV;
      x = (tt) => m.l + ((tt - ta) / Math.max(1, tb - ta)) * (W - m.l - m.r);
      y = (v) => Hh - m.b - (Math.max(0, v) / top) * (Hh - m.t - m.b);
      let g = "";
      for (let v = 0; v <= top; v += stepV) g += `<line x1="${m.l}" x2="${W - m.r}" y1="${y(v)}" y2="${y(v)}" stroke="#e6edf4"/><text x="${m.l - 7}" y="${y(v) + 4}" font-size="12" fill="#56657a" text-anchor="end">${v}</text>`;
      g += `<text x="${m.l - 7}" y="12" font-size="11.5" fill="#56657a" text-anchor="end">cm</text>`;
      // x ticks: months for long ranges, days for short ones
      const span = (tb - ta) / 864e5;
      let lastLab = "";
      view.forEach((p) => {
        const lab = span > 45 ? fMonth.format(p.t) : fKey.format(p.t);
        if (lab === lastLab) return;
        const first = lastLab === ""; lastLab = lab;
        if (first && span <= 45) return;
        if (span > 10 && span <= 45 && fWd.format(p.t) !== "Mon") return; // weekly ticks on Mondays
        const txt = span > 45 ? lab : new Intl.DateTimeFormat("en-GB", { timeZone: TZ, day: "numeric", month: "short" }).format(p.t);
        g += `<line x1="${x(p.t)}" x2="${x(p.t)}" y1="${m.t}" y2="${Hh - m.b}" stroke="#f1f4f7"/><text x="${x(p.t) + 3}" y="${Hh - 10}" font-size="12" fill="#44546a" font-weight="600">${esc(txt)}</text>`;
      });
      // threshold
      g += `<line x1="${m.l}" x2="${W - m.r}" y1="${y(TH)}" y2="${y(TH)}" stroke="#56657a" stroke-dasharray="5 4" stroke-width="1"/><text x="${W - m.r - 4}" y="${y(TH) - 5}" font-size="11.5" fill="#56657a" text-anchor="end" stroke="#fff" stroke-width="4" paint-order="stroke">${TH} cm: roughly climbable</text>`;
      // series
      const line = view.map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)},${y(p.v).toFixed(1)}`).join("");
      g += `<path d="${line}L${x(tb).toFixed(1)},${y(0)}L${x(ta).toFixed(1)},${y(0)}Z" fill="rgba(63,169,224,.22)"/><path d="${line}" fill="none" stroke="#0a6aa6" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round"/>`;
      const lp = view[view.length - 1];
      g += `<circle cx="${x(lp.t)}" cy="${y(lp.v)}" r="5" fill="#fff" stroke="#0a6aa6" stroke-width="2.4"/><text x="${x(lp.t) - 10}" y="${y(lp.v) - 10}" font-size="15" font-weight="800" fill="#0a6aa6" text-anchor="end" stroke="#fff" stroke-width="4" paint-order="stroke">${esc(cmTxt(lp.v))}</text>`;
      g += `<line id="ihl" x1="0" x2="0" y1="${m.t}" y2="${Hh - m.b}" stroke="#44546a" opacity="0"/><circle id="ihc" r="5.5" fill="#0a6aa6" stroke="#fff" stroke-width="2" opacity="0"/>`;
      box.innerHTML = `<svg viewBox="0 0 ${W} ${Hh}" tabindex="0" role="img" aria-describedby="icesum" aria-label="Chart: modeled ice thickness of ${esc(name)}, ${esc(fDay.format(ta))} to ${esc(fDay.format(tb))}. Use the arrow keys to read single values; all values are in the table below.">${g}</svg>`;
      svg = box.querySelector("svg");
      idx = -1;
      hint.textContent = KEYHINT;
      bind();
    }

    function show(i) {
      idx = Math.max(0, Math.min(view.length - 1, i));
      const p = view[idx];
      const hl = svg.querySelector("#ihl"), hc = svg.querySelector("#ihc");
      hl.setAttribute("x1", x(p.t)); hl.setAttribute("x2", x(p.t)); hl.setAttribute("opacity", ".45");
      hc.setAttribute("cx", x(p.t)); hc.setAttribute("cy", y(p.v)); hc.setAttribute("opacity", "1");
      hint.textContent = `${fDayShort.format(p.t)}, ${fTime.format(p.t)}: ${cmTxt(p.v)}${p.v >= TH ? "" : ` (below ${TH} cm)`}`;
    }
    function hide() {
      svg.querySelector("#ihl").setAttribute("opacity", "0"); svg.querySelector("#ihc").setAttribute("opacity", "0");
      idx = -1; hint.textContent = KEYHINT;
    }
    function nearest(clientX) {
      const r = svg.getBoundingClientRect();
      const px = ((clientX - r.left) / r.width) * W;
      let lo = 0, hi = view.length - 1;
      while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (x(view[mid].t) < px) lo = mid; else hi = mid; }
      return Math.abs(x(view[lo].t) - px) <= Math.abs(x(view[hi].t) - px) ? lo : hi;
    }
    function bind() {
      svg.addEventListener("pointermove", (e) => show(nearest(e.clientX)));
      svg.addEventListener("pointerdown", (e) => show(nearest(e.clientX)));
      svg.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse" && document.activeElement !== svg) hide(); });
      svg.addEventListener("blur", hide);
      svg.addEventListener("keydown", (e) => {
        const hrs = step / 3600e3, day = Math.round(24 / hrs), jump = e.shiftKey ? 7 * day : day;
        const cur = idx < 0 ? view.length - 1 : idx;
        let n = null;
        if (e.key === "ArrowLeft" || e.key === "ArrowDown") n = idx < 0 ? cur : cur - jump;
        else if (e.key === "ArrowRight" || e.key === "ArrowUp") n = idx < 0 ? cur : cur + jump;
        else if (e.key === "Home") n = 0;
        else if (e.key === "End") n = view.length - 1;
        else if (e.key === "Escape") { hide(); return; }
        if (n !== null) { e.preventDefault(); show(n); }
      });
    }

    document.querySelectorAll(".ice-range button").forEach((b) => b.addEventListener("click", () => {
      document.querySelectorAll(".ice-range button").forEach((o) => o.setAttribute("aria-pressed", String(o === b)));
      const d = Number(b.dataset.days);
      const v = d ? pts.filter((p) => p.t >= last.t - d * 864e5) : pts;
      view = v.length >= 2 ? v : pts;
      draw();
    }));
    draw();
    let rw = box.clientWidth;
    window.addEventListener("resize", () => {
      if (Math.abs(box.clientWidth - rw) < 24) return;
      rw = box.clientWidth; const keep = idx; draw(); if (keep >= 0) show(keep);
    });
  })();

  // ---------- sun: today bar + season chart ----------
  (function sun() {
    const a = timeToH((D.sun_range || "").split("-")[0]), b = timeToH((D.sun_range || "").split("-")[1]);
    const H0 = 6, H1 = 18, X = (h) => ((Math.max(H0, Math.min(H1, h)) - H0) / (H1 - H0)) * 100;
    let bar = `<div class="daybar">`;
    if (isFinite(a) && isFinite(b) && sunH > 0.01) bar += `<div class="win" style="left:${X(a)}%;width:${X(b) - X(a)}%"></div><span class="lbl" style="left:calc(${X(a)}% + 6px)">${esc(D.sun_range)}</span>`;
    bar += `</div><div class="dayticks"><span>6:00</span><span>9:00</span><span>12:00</span><span>15:00</span><span>18:00</span></div>`;
    $("daybar").innerHTML = `<div class="suntxt">Today: ${isFinite(sunH) ? (sunH > 0.01 ? `<b>${sunH.toFixed(1)} h</b> of direct sun` : "<b>no direct sun</b> on the ice") : "no sun data"}</div>` + bar;

    const data = SUN.filter((d) => d && d.date && isFinite(num(d.sun_hours)));
    if (!data.length) { $("sunchart").innerHTML = ""; $("sunhint").textContent = "No seasonal sun data available."; return; }
    const box = $("sunchart"), HINT = "Move over or tap the chart to see a date.";
    let W, Hh, x, y, svg;
    const m = { l: 34, r: 10, t: 14, b: 26 };
    const maxV = Math.max(1, Math.ceil(Math.max(...data.map((d) => num(d.sun_hours)))));
    // Drawn at the box's real pixel width, so the labels stay readable on phones.
    function draw() {
      W = Math.round(Math.max(280, Math.min(640, box.clientWidth || 600)));
      Hh = W < 480 ? 190 : 220;
      x = (i) => m.l + (i / Math.max(1, data.length - 1)) * (W - m.l - m.r);
      y = (v) => Hh - m.b - (v / maxV) * (Hh - m.t - m.b);
      const line = data.map((d, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(num(d.sun_hours)).toFixed(1)}`).join("");
      const area = `${line}L${x(data.length - 1)},${y(0)}L${x(0)},${y(0)}Z`;
      let g = "";
      for (let v = 0; v <= maxV; v += maxV > 6 ? 2 : 1) {
        g += `<line x1="${m.l}" x2="${W - m.r}" y1="${y(v)}" y2="${y(v)}" stroke="#eef2f6"/><text x="${m.l - 6}" y="${y(v) + 4}" font-size="11.5" fill="#6b7a90" text-anchor="end">${v} h</text>`;
      }
      let lastM = -1;
      data.forEach((d, i) => {
        const mo = new Date(d.date + "T12:00:00").getMonth();
        if (mo !== lastM) { lastM = mo; g += `<text x="${x(i) + 2}" y="${Hh - 8}" font-size="12" fill="#44546a" font-weight="600">${new Date(d.date + "T12:00:00").toLocaleDateString("en-GB", { month: "short" })}</text><line x1="${x(i)}" x2="${x(i)}" y1="${m.t}" y2="${Hh - m.b}" stroke="#f1f4f7"/>`; }
      });
      const today = new Date().toISOString().slice(0, 10);
      const ti = data.findIndex((d) => d.date === today);
      if (ti >= 0) g += `<line x1="${x(ti)}" x2="${x(ti)}" y1="${m.t}" y2="${Hh - m.b}" stroke="#0a6aa6" stroke-dasharray="3 3"/><text x="${x(ti)}" y="${m.t + 2}" font-size="11.5" font-weight="700" fill="#0a6aa6" text-anchor="middle">today</text>`;
      g += `<path d="${area}" fill="rgba(246,185,59,.22)"/><path d="${line}" fill="none" stroke="#f1a400" stroke-width="2.2"/>`;
      g += `<line id="hl" x1="0" x2="0" y1="${m.t}" y2="${Hh - m.b}" stroke="#44546a" opacity="0"/><circle id="hc" r="4.5" fill="#f1a400" stroke="#fff" stroke-width="2" opacity="0"/>`;
      box.innerHTML = `<svg viewBox="0 0 ${W} ${Hh}" role="img" aria-label="Hours of direct sun per day over the season">${g}</svg>`;
      svg = box.querySelector("svg");
      const hl = svg.querySelector("#hl"), hc = svg.querySelector("#hc");
      function show(e) {
        const r = svg.getBoundingClientRect();
        const px = ((e.clientX - r.left) / r.width) * W;
        const i = Math.max(0, Math.min(data.length - 1, Math.round(((px - m.l) / (W - m.l - m.r)) * (data.length - 1))));
        const d = data[i];
        hl.setAttribute("x1", x(i)); hl.setAttribute("x2", x(i)); hl.setAttribute("opacity", ".5");
        hc.setAttribute("cx", x(i)); hc.setAttribute("cy", y(num(d.sun_hours))); hc.setAttribute("opacity", "1");
        $("sunhint").textContent = `${new Date(d.date + "T12:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "long" })}: ${num(d.sun_hours).toFixed(1)} h of direct sun`;
      }
      svg.addEventListener("pointermove", show);
      svg.addEventListener("pointerdown", show);
      svg.addEventListener("pointerleave", (e) => {
        if (e.pointerType !== "mouse") return;
        hl.setAttribute("opacity", "0"); hc.setAttribute("opacity", "0"); $("sunhint").textContent = HINT;
      });
    }
    $("sunhint").textContent = HINT;
    draw();
    let rw = box.clientWidth;
    window.addEventListener("resize", () => { if (Math.abs(box.clientWidth - rw) >= 24) { rw = box.clientWidth; draw(); } });
  })();

  // ---------- map ----------
  (function map() {
    if (!isFinite(lat) || !isFinite(lon) || !window.L) { $("dmap").style.display = "none"; return; }
    // Touch screens: one finger scrolls the page, not the map, until the map is tapped once.
    const touch = window.matchMedia("(pointer: coarse)").matches;
    const m = L.map("dmap", { scrollWheelZoom: false, dragging: !touch }).setView([lat, lon], 14);
    if (touch) {
      const h = document.createElement("p");
      h.className = "maphint"; h.textContent = "Tap the map to move it. Pinch to zoom.";
      $("dmap").after(h);
      m.once("click", () => { m.dragging.enable(); h.textContent = "Drag to move the map. Pinch to zoom."; });
    }
    const topo = L.tileLayer("https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png", { maxZoom: 17, subdomains: "abc",
      attribution: 'Map data: &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors, SRTM | Map style: &copy; <a href="https://opentopomap.org">OpenTopoMap</a> (CC-BY-SA)' });
    const osm = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' });
    const sat = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", { maxZoom: 19, attribution: "Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics, and the GIS User Community" });
    topo.addTo(m);
    L.control.layers({ Terrain: topo, Map: osm, Satellite: sat }, null, { collapsed: true }).addTo(m);
    const s = modeled ? 34 : 18;
    L.marker([lat, lon], { icon: L.divIcon({ className: "", iconSize: [s, s],
      html: `<div style="width:100%;height:100%;border-radius:99px;background:${COLORS[c]};border:3px solid #fff;box-shadow:0 2px 8px rgba(0,0,0,.35);display:grid;place-items:center;color:${c === "thin" || c === "mid" ? "#0b4d78" : "#fff"};font-weight:800;font-size:12px;font-family:system-ui">${modeled ? Math.round(t * 100) : ""}</div>` }) })
      .addTo(m).bindTooltip(esc(name));
    const cp = $("copyc");
    if (cp) cp.addEventListener("click", () => {
      const txt = `${lat.toFixed(6)}, ${lon.toFixed(6)}`;
      (navigator.clipboard ? navigator.clipboard.writeText(txt) : Promise.reject()).then(() => { cp.textContent = "Copied ✓"; }).catch(() => { cp.textContent = txt; });
    });
  })();

  // ---------- photos ----------
  const ratingTxt = (v) => ({ 3: "good", 2: "marginal", 1: "poor" }[Number(v)] || String(v || ""));
  function fmtDate(s) {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(s || ""));
    return m ? `${m[3]}.${m[2]}.${m[1]}` : String(s || "");
  }
  async function loadImages() {
    const st = $("imgStatus"), gal = $("gallery");
    st.textContent = "Loading …"; gal.innerHTML = "";
    try {
      // merged entries keep the photos uploaded under their old UIDs
      const uids = [D.uid].concat(Array.isArray(D.merged_uids) ? D.merged_uids : []);
      const lists = await Promise.all(uids.map(async (u, i) => {
        const res = await fetch(`${API_BASE}/api/images?uid=${u}`);
        if (!res.ok) { if (i === 0) throw new Error("HTTP " + res.status); return []; }
        const j = await res.json();
        return Array.isArray(j) ? j : [];
      }));
      const all = [].concat(...lists);
      const now = new Date();
      const start = `${now.getMonth() >= 9 ? now.getFullYear() : now.getFullYear() - 1}-10-01`;
      const arr = Array.isArray(all) ? all.filter((x) => !x.shot_date || x.shot_date >= start) : [];
      if (!arr.length) { st.textContent = "No photos this season yet – be the first to share the conditions."; return; }
      st.textContent = `${arr.length} photo${arr.length > 1 ? "s" : ""} this season`;
      const groups = {};
      arr.forEach((x) => { const k = [x.shot_date || "", x.rating || "", x.comment || ""].join("||"); (groups[k] = groups[k] || []).push(x); });
      gal.innerHTML = Object.values(groups)
        .sort((a, b) => String(b[0].shot_date || "").localeCompare(String(a[0].shot_date || "")))
        .map((g) => {
          const f = g[0] || {};
          const imgs = g.filter((x) => x.public_url).map((x) => `<a href="${esc(x.public_url)}" target="_blank" rel="noopener"><img src="${esc(x.public_url)}" alt="Photo" loading="lazy"/></a>`).join("");
          return `<div class="ph"><div class="imgs">${imgs}</div><div class="cap"><b>${esc(fmtDate(f.shot_date))}</b><span class="rate r${Number(f.rating) || 0}">${esc(ratingTxt(f.rating))}</span>${f.comment ? `<div style="margin-top:6px">${esc(f.comment)}</div>` : ""}</div></div>`;
        }).join("");
    } catch (e) {
      st.textContent = "Photos could not be loaded (" + (e && e.message ? e.message : e) + ").";
    }
  }

  let rating = 3;
  document.querySelectorAll("#ratingSeg button").forEach((b) => b.addEventListener("click", () => {
    rating = +b.dataset.v;
    document.querySelectorAll("#ratingSeg button").forEach((o) => o.classList.toggle("on", o === b));
  }));
  const elFile = $("file"), drop = $("drop");
  let picked = [];
  function setFiles(list) {
    picked = Array.from(list || []).filter((f) => f.type && f.type.startsWith("image/"));
    $("fileStatus").textContent = !picked.length ? "No files selected" : picked.length === 1 ? picked[0].name : `${picked.length} files selected`;
  }
  elFile.addEventListener("change", () => setFiles(elFile.files));
  ["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", (e) => setFiles(e.dataTransfer && e.dataTransfer.files));
  const d0 = new Date();
  $("shotDate").value = `${d0.getFullYear()}-${String(d0.getMonth() + 1).padStart(2, "0")}-${String(d0.getDate()).padStart(2, "0")}`;

  async function compress(file) {
    if (!file || !file.type || !file.type.startsWith("image/")) return file;
    const img = await new Promise((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = rej; i.src = URL.createObjectURL(file); });
    const sc = Math.min(1, 1600 / Math.max(img.width, img.height));
    const cv = document.createElement("canvas");
    cv.width = Math.max(1, Math.round(img.width * sc)); cv.height = Math.max(1, Math.round(img.height * sc));
    cv.getContext("2d").drawImage(img, 0, 0, cv.width, cv.height);
    URL.revokeObjectURL(img.src);
    const blob = await new Promise((res) => cv.toBlob(res, "image/jpeg", 0.75));
    if (!blob) return file;
    return new File([blob], (file.name ? file.name.replace(/\.[^.]+$/, "") : "upload") + ".jpg", { type: "image/jpeg" });
  }
  $("btnUpload").addEventListener("click", async () => {
    const up = $("upStatus");
    if (!picked.length) { up.textContent = "Please choose a photo."; return; }
    if (!$("consent").checked) { up.textContent = "Please tick the consent box first."; return; }
    const shot = $("shotDate").value;
    if (!shot) { up.textContent = "Please set a date."; return; }
    const comment = $("comment").value.trim();
    let ok = 0;
    for (let i = 0; i < picked.length; i++) {
      let f = picked[i];
      try { up.textContent = `Photo ${i + 1}/${picked.length}: compressing …`; f = await compress(f); } catch (_) { f = picked[i]; }
      up.textContent = `Photo ${i + 1}/${picked.length}: uploading …`;
      const form = new FormData();
      form.append("file", f); form.append("uid", String(D.uid)); form.append("ice_name", D.name || "");
      form.append("rating", String(rating)); form.append("shot_date", shot);
      if (comment) form.append("comment", comment);
      try {
        const res = await fetch(`${API_BASE}/api/upload`, { method: "POST", body: form });
        const txt = await res.text();
        if (!res.ok) throw new Error(txt || "HTTP " + res.status);
        ok++;
      } catch (e) { up.textContent = "Upload failed: " + (e && e.message ? e.message : e); return; }
    }
    up.textContent = `Thank you! ${ok} photo${ok > 1 ? "s" : ""} uploaded.`;
    elFile.value = ""; setFiles([]); $("comment").value = "";
    loadImages();
  });
  loadImages();
})();
