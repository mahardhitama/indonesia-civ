// The city screen: a docked dashboard (a bottom sheet on phones) with the header, Penduduk (people, welfare and
// education), Ekonomi (yields and PDRB by lapangan usaha), Tenaga kerja, Sumber daya and Bandingkan. Plain HTML
// strings; render(el, model, handlers) fills `el`.
import { esc, int, pct } from "../../format.js";
import { compact, money, popShort, yieldValue } from "./fmt.js";
import { icon, glyph } from "../../ui/icon.js";
import { css } from "../../color.js";
import { isCapital } from "../../world.js";
import { bar } from "./charts.js";
import { rankCount, resourceValue, LAND } from "./model.js";
import { welfare, education, growthSpan } from "../../ui/infoPanel.js";

const TABS = [
  ["people", "Penduduk", "pop"],
  ["economy", "Ekonomi", "y-gold"],
  ["workforce", "Tenaga kerja", "y-production"],
  ["resources", "Sumber daya", "resources"],
  ["compare", "Bandingkan", "layers"],
];

const signed = (g) => (g == null ? "—" : `${g >= 0 ? "+" : "−"}${pct(Math.abs(g))}`);
const num = (x, d) => x.toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d });
const rankCache = new WeakMap();
function countOf(cities, key) {
  let m = rankCache.get(cities);
  if (!m) rankCache.set(cities, (m = new Map()));
  if (!m.has(key)) m.set(key, rankCount(cities, key));
  return m.get(key);
}

function rankBadge(rank, of, label, tip) {
  if (rank == null) return "";
  const tier = rank <= 10 ? "gold" : rank <= 50 ? "silver" : "bronze";
  return `<div class="cv-rank ${tier}" title="${esc(tip || `${label}: #${rank} dari ${of} kab/kota (1 = tertinggi)`)}">
    <span class="cv-medal">#${rank}</span><span class="cv-rank-l">${esc(label)}</span></div>`;
}

function lqBadge(lq, where) {
  if (lq == null) return "";
  const tip = `Kuosien lokasi: pangsa ini ${num(lq, 2)}× pangsa di ${where}`;
  const cls = lq >= 1.25 ? "hi" : lq <= 0.75 ? "lo" : "mid";
  return `<span class="cv-lq ${cls}" title="${esc(tip)}">×${num(lq, 1)}</span>`;
}

function medallion(id, fallback, bg, size = 18) {
  return `<span class="cv-med" style="--bg:${esc(bg)}">${icon(id, fallback, { size })}</span>`;
}

const kindOf = (c) => (/^Kota /.test(c.full || "") ? "Kota" : "Kabupaten");
const provName = (m) => m.prov?.name || "provinsi";

// --- header --------------------------------------------------------------------------------------------------------
function header(m) {
  const c = m.city;
  const cities = m.cityList;
  const col = css(m.stateRGB);
  const chips = m.states.map((s) => (s.index >= 0
    ? `<button class="chip" data-state="${s.index}" title="Buka ${esc(s.name)}">${esc(s.abbr)}</button>`
    : `<span class="chip">${esc(s.abbr)}</span>`)).join("");
  const perCap = c.gdp != null && c.gdp_population ? c.gdp / c.gdp_population : null;
  const r = c.ranks || {};
  const N = (k) => countOf(cities, k);
  const rp = c.ranks_province || {}, sameProv = cities.filter((x) => x.id.slice(0, 2) === c.id.slice(0, 2));
  const provRanks = [["population", "penduduk"], ["gdp", "PDRB"], ["gdp_per_capita", "PDRB/orang"], ["growth", "pertumbuhan"]]
    .filter(([k]) => rp[k] != null)
    .map(([k, l]) => `${l} #${rp[k]}/${sameProv.filter((x) => x.ranks_province?.[k] != null).length}`).join(" · ");
  return `
  <div class="sheet-grip cv-grip" aria-hidden="true"></div>
  <header class="cv-head" style="--sc:${col}">
    <div class="cv-ribbon" aria-hidden="true"></div>
    <button class="icon-btn cv-close" data-close aria-label="Tutup Tampilan Kota (Esc)" title="Kembali ke peta (Esc)">${icon("close", "✕", { size: 13 })}</button>
    <div class="cv-kind">Tampilan Kota · ${kindOf(c)}</div>
    <div class="cv-title">
      <div class="cv-crest" aria-hidden="true"><span>${esc(popShort(c.population))}</span></div>
      <div class="cv-tt">
        <h2 class="cv-name" tabindex="-1">${isCapital(c) ? `<span class="cv-cap" title="Ibu kota negara">★</span> ` : ""}${esc(c.name)}</h2>
        <div class="cv-full">${esc(c.full || "")}</div>
        ${chips ? `<div class="chips">${chips}</div>` : ""}
      </div>
    </div>
    <div class="cv-headline">
      <div class="cv-big"><span class="lbl">${icon("pop", "👥", { size: 13 })} Penduduk</span><b>${int(c.population)}</b></div>
      <div class="cv-big"><span class="lbl">${icon("y-gold", "💰", { size: 13 })} PDRB${c.gdp_year ? ` ${c.gdp_year}` : ""}</span><b>${money(c.gdp)}</b>${
        perCap != null ? `<span class="cv-sub">${money(perCap)} per orang</span>` : ""}${growthSpan(c).replace(/^ · /, "")}</div>
    </div>
    <div class="cv-ranks" aria-label="Peringkat di antara ${cities.length} kab/kota">
      ${rankBadge(r.population, N("population"), "Penduduk")}
      ${rankBadge(r.gdp, N("gdp"), "PDRB")}
      ${rankBadge(r.gdp_per_capita, N("gdp_per_capita"), "PDRB / orang")}
      ${rankBadge(r.growth, N("growth"), "Pertumbuhan", r.growth != null ? `Pertumbuhan ekonomi: #${r.growth} dari ${N("growth")} (1 = tercepat)` : "")}
    </div>
    ${provRanks ? `<div class="cv-provrank" title="Peringkat di dalam provinsi (1 = tertinggi)">Di ${esc(m.states[0]?.abbr || "provinsi")}: ${provRanks}</div>` : ""}
  </header>
  <nav class="cv-tabs" aria-label="Bagian Tampilan Kota">
    ${TABS.map(([id, label, ic]) => `<button type="button" data-tab="${id}">${icon(ic, "•", { size: 14 })}<span>${label}</span></button>`).join("")}
  </nav>`;
}

// --- people --------------------------------------------------------------------------------------------------------
function people(m) {
  const c = m.city, n = m.nation.nation;
  const empShare = c.employed != null && c.population > 0 ? c.employed / c.population : null;
  const multi = m.tiles.length > 1;
  const tilesNote = multi
    ? `Di peta, tiap heksagon kab/kota ini menampilkan <b>≈ penduduk</b> (kepadatan × luas heksagon, sebuah perkiraan) dan
       <b>tutupan lahan utama</b>-nya${m.residentsSum > 0
        ? `. Menurut perkiraan itu, ${m.tiles.length} heksagon ini dihuni sekitar ${compact(m.residentsSum)} orang` : ""}.`
    : `Kab/kota ini muat dalam satu heksagon peta (sekitar ${compact(m.hexArea)} km²), ditampilkan bersama kotanya.`;
  return `
  <section class="cv-sec" id="cv-people" data-sec="people" aria-labelledby="cv-h-people">
    <h3 id="cv-h-people">${icon("pop", "👥", { size: 15 })}Penduduk</h3>
    <p class="cv-lead">${int(c.population)} jiwa${c.employed != null ? `, ${int(c.employed)} bekerja (${pct(empShare)} penduduk)` : ""}.</p>
    <div class="cv-card">${welfare(c, n)}</div>
    <h4 class="cv-h4">Pendidikan</h4>
    <div class="cv-card">${education(c, n) || `<p class="muted cv-note">Tidak ada data pendidikan.</p>`}</div>
    <p class="cv-note">APS 16–18 dan melek huruf hanya tampil di sini, tidak sebagai lensa: kurang dari 90% kab/kota punya datanya.</p>
    <div class="cv-legend-tiles">${tileLegend(m)}<p>${tilesNote}</p></div>
  </section>`;
}

function tileLegend(m) {
  const counts = new Map();
  for (const t of m.tiles) if (t.land) counts.set(t.land.key, (counts.get(t.land.key) || 0) + 1);
  return `<div class="cv-tl">${LAND.filter((g) => counts.has(g.key)).map((g) =>
    `<span class="cv-tl-i"><i style="background:${esc(m.landColor(g.key))}"></i>${esc(g.label)} <small>${counts.get(g.key)}</small></span>`).join("")}</div>`;
}

// --- economy -------------------------------------------------------------------------------------------------------
function economy(m) {
  const c = m.city, nat = m.nation, p = m.prov;
  const r = c.ranks || {};
  const cities = m.cityList;
  const perCap = c.gdp != null && c.gdp_population ? c.gdp / c.gdp_population : null;
  const pPerCap = p?.gdp && p.gdp_population ? p.gdp / p.gdp_population : null;
  const yields = nat.yields.map((y) => {
    const v = c.yields?.[y.key];
    const rk = r[y.key];
    return `<div class="cv-yield" style="--yc:${esc(y.color)}" title="${esc(y.label)}: ${esc(y.description || "")}">
      <div class="ico">${glyph(y, 20)}</div><div class="val">${v == null ? "—" : yieldValue(y, v)}</div>
      <div class="lbl">${esc(y.key === "gold" ? "PDRB" : y.label)}</div>
      ${rk != null ? `<div class="rk">#${rk} <small>dari ${countOf(cities, y.key)}</small></div>` : ""}</div>`;
  }).join("");
  const gi = m.gdpInds;
  const maxShare = gi.length ? Math.max(...gi.map((d) => Math.max(d.share, d.refShare))) : 1;
  const gdpRow = (d) => `<div class="cv-ind" title="${esc(d.letter ? `${d.letter}. ` : "")}${esc(d.label)}: ${money(d.value)} (${pct(d.share)} PDRB; ${esc(provName(m))} ${pct(d.refShare)})">
      <span class="cv-ind-ic" style="--bg:${esc(d.color)}">${icon(d.icon, "•", { size: 13 })}</span>
      <span class="cv-ind-n">${esc(d.short)}${lqBadge(d.lq, provName(m))}</span>
      <span class="cv-ind-v">${money(d.value)} <small>${pct(d.share, 0)}</small></span>
      ${bar(d.share / maxShare, d.lq != null && d.lq >= 1.25 ? "#9fd76a" : "#c9a45c", p ? d.refShare / maxShare : null)}
    </div>`;
  return `
  <section class="cv-sec" id="cv-economy" data-sec="economy" aria-labelledby="cv-h-economy">
    <h3 id="cv-h-economy">${icon("y-gold", "💰", { size: 15 })}Ekonomi</h3>
    <div class="cv-gdp">
      <div><span class="lbl">PDRB${c.gdp_year ? ` (${c.gdp_year})` : ""}</span><b>${money(c.gdp)}</b>${r.gdp != null ? `<small>#${r.gdp} dari ${countOf(cities, "gdp")}</small>` : ""}</div>
      <div><span class="lbl">PDRB per orang</span><b>${money(perCap)}</b>${
        pPerCap ? `<small class="${perCap >= pPerCap ? "good" : "bad"}">${esc(provName(m))} ${money(pPerCap)}</small>` : ""}</div>
      <div><span class="lbl">Pangsa PDRB ${esc(provName(m))}</span><b>${c.gdp != null && p?.gdp ? pct(c.gdp / p.gdp, 1) : "—"}</b>${
        p?.population ? `<small>${pct(c.population / p.population, 1)} penduduk</small>` : ""}</div>
    </div>
    <h4 class="cv-h4">Hasil <span class="muted">peringkat di antara kab/kota</span></h4>
    <div class="cv-yields">${yields}</div>
    <h4 class="cv-h4">PDRB menurut lapangan usaha <span class="muted">garis = pangsa ${esc(provName(m))}</span></h4>
    ${gi.length ? `<div class="cv-inds">${gi.slice(0, 8).map(gdpRow).join("")}</div>
      ${gi.length > 8 ? `<details class="cv-more"><summary>Semua ${gi.length} lapangan usaha</summary><div class="cv-inds">${gi.slice(8).map(gdpRow).join("")}</div></details>` : ""}`
      : `<p class="muted cv-note">Tidak ada rincian lapangan usaha untuk kab/kota ini.</p>`}
    <p class="cv-note">${esc(nat.gdp_vintage || "BPS, PDRB kabupaten/kota")}. Atas dasar harga berlaku, dihitung di tempat kegiatan berlangsung; pangsa dihitung dari total PDRB kab/kota. ×N = pangsa lapangan usaha ini dibanding pangsanya di PDRB provinsi.</p>
  </section>`;
}

// --- workforce -----------------------------------------------------------------------------------------------------
function workforce(m) {
  const cards = m.inds.map((d) => {
    const spec = d.lq != null && d.lq >= 1.25;
    return `<div class="cv-bld${spec ? " spec" : ""}" title="${esc(d.label)}: ${int(d.jobs)} penduduk bekerja (${pct(d.share)}; ${esc(provName(m))} ${pct(d.refShare)})">
      ${medallion(d.icon, "•", d.color, 17)}
      <div class="cv-bld-t"><span class="cv-bld-n">${esc(d.short)}</span>
        <span class="cv-bld-v">${compact(d.jobs)} <small>${pct(d.share, 1)}</small></span></div>
      ${lqBadge(d.lq, provName(m))}
    </div>`;
  }).join("");
  return `
  <section class="cv-sec" id="cv-workforce" data-sec="workforce" aria-labelledby="cv-h-workforce">
    <h3 id="cv-h-workforce">${icon("y-production", "⚙️", { size: 15 })}Tenaga kerja</h3>
    <p class="cv-lead">Di mana ${c_emp(m)} penduduk yang bekerja mencari nafkah, menurut tiga kelompok lapangan usaha BPS. <span class="cv-lq hi">×N</span> membandingkan pangsanya dengan ${esc(provName(m))}.</p>
    <div class="cv-blds">${cards || `<p class="muted cv-note">Tidak ada data tenaga kerja.</p>`}</div>
    <p class="cv-note">BPS, Sakernas Agustus (${esc(m.nation.vintage)}): penduduk bekerja menurut tempat tinggal.</p>
  </section>`;
}
const c_emp = (m) => (m.city.employed == null ? "—" : int(m.city.employed));

// --- resources -----------------------------------------------------------------------------------------------------
function resources(m) {
  const list = m.sites.map((s, k) => {
    const t = s.type;
    const val = resourceValue(s.item, t, compact);
    return `<button type="button" class="cv-site" data-site="${k}" title="Terbang ke ${esc(s.item.name)}">
      <span class="cv-med" style="--bg:${esc(t?.color || "#3a4a5e")}">${glyph(t, 16)}</span>
      <span class="cv-site-t"><b>${esc(s.item.name)}</b><small>${esc(t?.name || s.item.type)}${s.item.state ? ` · ${esc(s.item.state)}` : ""}</small>
        ${s.item.detail ? `<small class="cv-site-d">${esc(s.item.detail)}</small>` : ""}</span>
      <span class="cv-site-v">${esc(val)}<i aria-hidden="true">›</i></span>
    </button>`;
  }).join("");
  const mw = m.sites.filter((s) => s.type?.unit === "MW").reduce((a, s) => a + (s.item.value || 0), 0);
  const summary = m.sites.length
    ? `<p class="cv-lead">${m.sites.length} pembangkit dipetakan${
      mw ? ` · ${mw >= 1000 ? `${num(mw / 1000, 1)} GW` : `${Math.round(mw)} MW`} kapasitas yang dipetakan` : ""}. Klik untuk terbang ke sana.</p>`
    : `<p class="muted cv-note">Tidak ada pembangkit listrik yang dipetakan di kab/kota ini. Hanya pembangkit besar yang dipetakan (tiap jenis punya ambang ukuran).</p>`;
  return `
  <section class="cv-sec" id="cv-resources" data-sec="resources" aria-labelledby="cv-h-resources">
    <h3 id="cv-h-resources">${icon("resources", "⛏️", { size: 15 })}Sumber daya</h3>
    ${summary}
    <div class="cv-sites">${list}</div>
    ${m.sites.length ? `<p class="cv-note">Pembangkit (WRI GPPD) yang tercatat di kab/kota ini. Hanya yang dipetakan, bukan total kapasitas terpasang.</p>` : ""}
  </section>`;
}

// --- compare -------------------------------------------------------------------------------------------------------
const COMPARE = {
  size: [
    ["Penduduk", (c) => c.population, (v) => popShort(v)],
    ["PDRB / orang", (c) => (c.gdp != null && c.gdp_population ? c.gdp / c.gdp_population : null), money],
    ["Pertumbuhan", (c) => (Number.isFinite(c.growth) ? c.growth : null), (v) => signed(v)],
    ["TPT", (c) => c.unemployment, (v) => pct(v)],
  ],
  social: [
    ["IPM", (c) => c.social?.ipm?.value ?? null, (v) => num(v, 1)],
    ["Lama sekolah", (c) => c.social?.rls?.value ?? null, (v) => `${num(v, 1)} th`],
    ["Miskin", (c) => c.social?.poverty?.value ?? null, (v) => pct(v)],
    ["Internet", (c) => c.social?.internet?.value ?? null, (v) => pct(v, 0)],
  ],
};

export function compareTable(m, set = "size") {
  const rows = [m.city, ...m.peers];
  const cols = COMPARE[set] || COMPARE.size;
  const max = cols.map(([, f]) => Math.max(...rows.map((c) => Math.abs(f(c) ?? 0))) || 1);
  return `<div class="cv-cmp" role="table" aria-label="${esc(m.city.name)} dan pembandingnya">
    <div class="cv-cmp-r cv-cmp-h" role="row"><span role="columnheader">Kab/kota</span>${cols.map(([l]) => `<span role="columnheader">${esc(l)}</span>`).join("")}</div>
    ${rows.map((c, k) => `<div class="cv-cmp-r${k === 0 ? " me" : ""}" role="row">
      <span role="cell">${k === 0 ? `<b class="cv-cmp-n">${esc(c.name)}</b>` : `<button type="button" class="cv-cmp-n" data-peer="${esc(c.id)}" title="Buka ${esc(c.full || c.name)} di Tampilan Kota">${esc(c.name)}</button>`}<small>${esc((c.states || []).join("–"))}</small></span>
      ${cols.map(([, f, fmt], j) => {
        const v = f(c);
        const col = v != null && v < 0 ? "#f08a6a" : k === 0 ? "#ecd08e" : "#8fa6bd";
        return `<span role="cell"><em>${v == null ? "—" : esc(fmt(v))}</em>${bar(v == null ? 0 : Math.abs(v) / max[j], col)}</span>`;
      }).join("")}
    </div>`).join("")}
  </div>`;
}

function compare(m) {
  return `
  <section class="cv-sec" id="cv-compare" data-sec="compare" aria-labelledby="cv-h-compare">
    <h3 id="cv-h-compare">${icon("layers", "⚖️", { size: 15 })}Bandingkan</h3>
    <p class="cv-lead">${m.peers.length} kab/kota dengan jumlah penduduk terdekat. Klik untuk membukanya.</p>
    <div class="cv-seg" role="group" aria-label="Ukuran">
      <button type="button" data-set="size" aria-pressed="true">Ukuran &amp; ekonomi</button>
      <button type="button" data-set="social" aria-pressed="false">Kesejahteraan &amp; pendidikan</button>
    </div>
    <div data-compare>${compareTable(m, "size")}</div>
  </section>`;
}

function footer(m) {
  const nat = m.nation;
  return `<div class="cv-foot">Sumber: BPS (${esc(nat.vintage)})${nat.gdp_vintage ? `; PDRB: ${esc(nat.gdp_vintage)}` : ""}; upah minimum:
    keputusan gubernur 2026; pembangkit: WRI Global Power Plant Database. Peringkat di antara ${m.cityList.length} kab/kota.
    <a href="#" data-pedia>Almanak ›</a></div>`;
}

/**
 * Scrolls the dock to a section (its tab id, e.g. "economy"); re-aligned while the layout settles, for up to 4 s or
 * until the user scrolls themselves.
 */
export function goToSection(el, id) {
  const sec = el?.querySelector(`[data-sec="${id}"]`);
  if (!sec) return false;
  const align = () => {
    const nav = el.querySelector(".cv-tabs");
    el.scrollTop = Math.max(0, sec.offsetTop - (nav?.offsetHeight || 0) - 4);
    el.onscroll?.(); // the tab spy (a scroll event is not always sent for a programmatic jump)
  };
  align();
  let ro = null;
  const stop = () => {
    ro?.disconnect();
    ro = null;
    for (const t of ["wheel", "touchstart", "keydown", "pointerdown"]) el.removeEventListener(t, stop);
  };
  for (const t of ["wheel", "touchstart", "keydown", "pointerdown"]) el.addEventListener(t, stop, { passive: true });
  if (typeof ResizeObserver === "function") {
    ro = new ResizeObserver(() => { if (sec.isConnected) align(); else stop(); });
    for (const c of el.children) ro.observe(c);
  }
  setTimeout(stop, 4000);
  return true;
}

/** Fill the dock. handlers: {onClose, onState(idx), onPeer(id), onSite(site), onSiteHover(site|null), onPedia}. */
export function render(el, m, h) {
  el.classList.add("cv-dock");
  el.style.setProperty("--sc", css(m.stateRGB));
  el.innerHTML = header(m) + people(m) + economy(m) + workforce(m) + resources(m) + compare(m) + footer(m);
  el.scrollTop = 0;

  el.querySelector("[data-close]").onclick = () => h.onClose();
  el.querySelectorAll("[data-state]").forEach((b) => (b.onclick = () => h.onState(+b.dataset.state)));
  el.querySelector("[data-pedia]").onclick = (e) => { e.preventDefault(); h.onPedia(); };

  // Sites: hover lights the hex on the map, click flies there.
  el.querySelectorAll("[data-site]").forEach((b) => {
    const s = m.sites[+b.dataset.site];
    b.onclick = () => h.onSite(s);
    b.onmouseenter = b.onfocus = () => h.onSiteHover(s);
    b.onmouseleave = b.onblur = () => h.onSiteHover(null);
  });

  // Compare: metric sets and peer links (delegated, the table is re-rendered).
  const cmp = el.querySelector("[data-compare]");
  el.querySelectorAll("[data-set]").forEach((b) => (b.onclick = () => {
    el.querySelectorAll("[data-set]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    cmp.innerHTML = compareTable(m, b.dataset.set);
  }));
  cmp.addEventListener("click", (e) => {
    const b = e.target.closest("[data-peer]");
    if (b) h.onPeer(b.dataset.peer);
  });

  // Tabs scroll to their section; the active tab follows the scroll position.
  const nav = el.querySelector(".cv-tabs");
  const tabs = [...el.querySelectorAll("[data-tab]")];
  const secs = tabs.map((t) => el.querySelector(`[data-sec="${t.dataset.tab}"]`));
  tabs.forEach((t, k) => (t.onclick = () => {
    const top = secs[k].offsetTop - nav.offsetHeight - 4;
    el.scrollTo({ top, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }));
  const spy = () => {
    const y = el.scrollTop + nav.offsetHeight + 24;
    let k = 0;
    secs.forEach((s, j) => { if (s.offsetTop <= y) k = j; });
    if (el.scrollTop + el.clientHeight >= el.scrollHeight - 4) k = secs.length - 1;
    tabs.forEach((t, j) => t.classList.toggle("on", j === k));
  };
  el.onscroll = spy;
  spy();
}
