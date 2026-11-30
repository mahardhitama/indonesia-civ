// Shared building blocks for the city and state panels (both render into #city-panel).
import { compact, dollars, esc, int, money, pct, yieldValue } from "../format.js";
import { icon, glyph } from "./icon.js";

// Lapangan usaha → an industry glyph: SVG icons i-<key> from icons.js; these emoji are only the fallback.
export const DISTRICT_ICON = {
  pertanian: "🌾", pertambangan: "⛏️", industri: "🏭", listrik_gas: "⚡", air_limbah: "🚰", konstruksi: "🏗️",
  perdagangan: "🛍️", transportasi: "🚢", akomodasi: "🍽️", informasi: "📡", keuangan: "🏦", real_estat: "🏘️",
  jasa_perusahaan: "🗂️", pemerintahan: "🏛️", pendidikan: "🎓", kesehatan: "🏥", jasa_lainnya: "🎭", jasa: "🔧",
};

const panelEl = () => document.getElementById("city-panel");
const NO_DATA = `<span class="muted">tidak ada data</span>`;

// Yield tiles; `ranks` (optional) adds "#3 dari 38" under each.
export function yieldGrid(nation, yields, ranks = null, rankOf = 0) {
  return nation.yields
    .map((y) => {
      const v = yields?.[y.key];
      const r = ranks?.[y.key];
      const label = y.key === "gold" ? "PDRB" : y.label;
      return `<div class="yield-tile" title="${esc(y.label)}${y.key === "gold" ? " (PDRB)" : ""}: ${esc(y.description || "")}">
        <div class="ico" style="color:${esc(y.color)}">${glyph(y, 20)}</div>
        <div class="val" style="color:${esc(y.color)}">${v == null ? "—" : yieldValue(y, v).replace(/^(-?)Rp /, "$1<small>Rp</small>")}</div>
        <div class="lbl">${esc(label)}</div>
        ${r ? `<div class="rank" title="Peringkat di antara ${rankOf} provinsi (1 = terbesar)">#${r} dari ${rankOf}</div>` : ""}</div>`;
    })
    .join("");
}

// One "value ▲ nasional value" row. higherIsGood: true / false / null (neutral). A null value reads "tidak ada data".
export function statRow(ic, fallback, label, v, nv, fmt, higherIsGood, note = "") {
  let cmp = "";
  if (v != null && nv != null && nv !== 0) {
    const ratio = v / nv;
    const cls = Math.abs(ratio - 1) < 0.03 || higherIsGood == null ? "" : (higherIsGood ? ratio >= 1 : ratio <= 1) ? "good" : "bad";
    // Within 3% of the national value reads as level: no arrow, no colour (the colour uses the same band).
    const arrow = Math.abs(ratio - 1) < 0.03 ? "≈" : ratio > 1 ? "▲" : "▼";
    cmp = `<span class="cmp ${cls}">${arrow} nasional ${fmt(nv)}</span>`;
  }
  const val = v == null ? NO_DATA : `<b>${fmt(v)}</b>`;
  return `<div class="stat-row"><span class="sl">${icon(ic, fallback, { size: 14 })}${esc(label)}</span><span>${val}${cmp}${note ? ` <span class="cmp">${note}</span>` : ""}</span></div>`;
}

const yrs = (v) => (v.toLocaleString("id-ID", { minimumFractionDigits: 1, maximumFractionDigits: 2 }) + " th");
const idx = (v) => v.toLocaleString("id-ID", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const yr = (e) => (e?.year ? `${e.year}` : "");
// The national value of a panel indicator in the same year as the area's own ({value, year}), else null.
const natOf = (n, key, e) => (e?.year != null ? n?.social?.[key]?.[e.year] ?? null : null);

// Work and welfare: open unemployment (vs the national rate) and, for a kab/kota, its BPS welfare figures.
export function welfare(o, n) {
  const s = o.social || {};
  const w = s.wage;
  const wageNote = w ? `${w.kind === "UMP" ? "UMP provinsi" : "UMK"} ${w.year}` : "";
  return `
    ${statRow("unemployment", "😐", "Pengangguran terbuka (TPT)", o.unemployment, n.unemployment, (x) => pct(x), false)}
    ${o.social ? `
    ${statRow("g-life", "🧭", "IPM", s.ipm?.value, natOf(n, "ipm", s.ipm), idx, true, yr(s.ipm))}
    ${statRow("l-poverty", "🥣", "Penduduk miskin", s.poverty?.value, natOf(n, "poverty", s.poverty), (x) => pct(x), false, yr(s.poverty))}
    ${statRow("l-income", "💵", "Upah minimum / bulan", w?.value, null, dollars, true, wageNote)}` : ""}`;
}

// Education (BPS): years of schooling, school participation 16–18, literacy and internet use. APS and literacy have
// no lens (too few kab/kota have them), so they appear only here; a kab/kota without a value says so.
export function education(o, n = null) {
  const s = o.social;
  if (!s) return "";
  return `
    ${statRow("l-degrees", "🏫", "Rata-rata lama sekolah", s.rls?.value, natOf(n, "rls", s.rls), yrs, true, yr(s.rls))}
    ${statRow("pedia", "🎓", "Harapan lama sekolah", s.hls?.value, natOf(n, "hls", s.hls), yrs, true, yr(s.hls))}
    ${statRow("pedia", "🧒", "Partisipasi sekolah 16–18 (APS)", s.aps_16_18?.value, null, (x) => pct(x), true, yr(s.aps_16_18))}
    ${statRow("pedia", "📖", "Melek huruf (15+)", s.literacy?.value, null, (x) => pct(x), true, yr(s.literacy))}
    ${statRow("l-broadband", "📶", "Akses internet (5+)", s.internet?.value, null, (x) => pct(x), true, yr(s.internet))}`;
}

// Workers by field (BPS Sakernas). ref = an area to compare shares with (the province for a kab/kota) or null.
// limit = max rows (0 = all).
export function industries(o, nation, limit = 0, ref = null) {
  const total = o.employed || 1;
  const rTotal = ref?.employed || 0;
  let rows = Object.entries(o.jobs || {})
    .filter(([, v]) => v > 0)
    .sort((a, b) => b[1] - a[1]);
  if (limit) rows = rows.slice(0, limit);
  if (!rows.length) return `<p class="muted">Tidak ada data tenaga kerja.</p>`;
  const maxShare = rows[0][1] / total;
  return rows
    .map(([k, v]) => {
      const share = v / total;
      const rShare = rTotal ? (ref.jobs?.[k] || 0) / rTotal : 0;
      const lq = rShare > 0 ? share / rShare : 1;
      const tip = `Pangsa pekerja ${num1(lq)}× pangsa di ${ref?.name || "provinsi"}`;
      const badge = lq >= 1.3 ? `<span class="lq hi" title="${esc(tip)}">×${num1(lq)}</span>`
        : lq <= 0.6 ? `<span class="lq lo" title="${esc(tip)}">×${num1(lq)}</span>` : "";
      return `<div class="ind"><span aria-hidden="true">${icon(`i-${k}`, DISTRICT_ICON[k] || "•")}</span>
        <span>${esc(nation.industries?.[k] || k)}${badge}</span><span class="n">${compact(v)} · ${pct(share, 0)}</span>
        <div class="bar"><i style="width:${(share / maxShare) * 100}%;background:${lq >= 1.3 ? "#9fd76a" : "#c9a45c"}"></i></div></div>`;
    })
    .join("");
}
const num1 = (x) => x.toLocaleString("id-ID", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

export const gdpRow = (o) =>
  `<div class="stat-row"><span class="sl">${icon("y-gold", "💰", { size: 14 })}PDRB${o.gdp_year ? ` (${o.gdp_year})` : ""}</span><span>${
    o.gdp == null ? NO_DATA : `<b>${money(o.gdp)}</b>${o.gdp_population ? `<span class="cmp">${money(o.gdp / o.gdp_population)} per orang</span>` : ""}`}</span></div>`;

// " · ▲ 5,9% 2024–2025" from growth / growth_years: real PDRB growth (ADHK), not population.
// Empty when growth is missing (null means "not measured", never zero).
export function growthSpan(o) {
  if (!Number.isFinite(o?.growth)) return "";
  const yrs = Array.isArray(o.growth_years) && o.growth_years.length === 2 ? o.growth_years : null;
  const p = `${o.growth >= 0 ? "+" : "−"}${pct(Math.abs(o.growth))}`;
  const tip = `Pertumbuhan ekonomi (PDRB atas dasar harga konstan)${yrs ? ` ${yrs[0]}–${yrs[1]}` : ""}: ${p}`;
  const cls = o.growth >= 0 ? "good" : "bad";
  return ` · <span class="growth ${cls}" title="${esc(tip)}">${o.growth >= 0 ? "▲" : "▼"} ${pct(Math.abs(o.growth))}${
    yrs ? ` <span class="since">ekonomi ${yrs[1]}</span>` : ""}</span>`;
}

export const popLine = (o, extra = "") =>
  `<div class="cp-pop">${icon("pop", "👥", { size: 16 })} <b>${int(o.population)}</b> jiwa · ${o.employed == null ? "—" : int(o.employed)} bekerja${extra}</div>`;

/**
 * Fill and show the panel.
 * spec: {kind: "city"|"state", kindLabel, stripe, title, sub, headExtra, sections: [{title, html}], foot, onClose, onPedia, wire(panel)}
 */
export function showPanel(spec) {
  const panel = panelEl();
  panel.dataset.kind = spec.kind;
  const kindLabel = spec.kindLabel || (spec.kind === "state" ? "Provinsi" : "Kabupaten/Kota");
  panel.setAttribute("aria-label", `${kindLabel}: ${spec.title}`);
  panel.innerHTML = `
    <div class="sheet-grip" aria-hidden="true"></div>
    <div class="cp-head">
      <div class="stripe" style="background:${spec.stripe}"></div>
      <button class="icon-btn cp-close" aria-label="Tutup panel (Esc)" title="Tutup (Esc)">${icon("close", "✕", { size: 13 })}</button>
      <div class="cp-kind">${esc(kindLabel)}</div>
      <h2 class="cp-name">${spec.titleHtml ?? esc(spec.title)}</h2>
      ${spec.sub ? `<div class="cp-full">${spec.sub}</div>` : ""}
      ${spec.headExtra || ""}
    </div>
    ${spec.sections.filter(Boolean).map((s) => `<section class="cp-section"><h3>${s.title}</h3>${s.html}</section>`).join("")}
    <div class="cp-foot">${spec.foot || ""} <a href="#" data-pedia>Almanak ›</a></div>`;
  panel.hidden = false;
  panel.scrollTop = 0;
  panel.classList.remove("dragging-sheet");
  panel.style.transform = "";
  document.body.classList.add("panel-open");
  panel.querySelector(".cp-close").onclick = spec.onClose;
  panel.querySelector("[data-pedia]").onclick = (e) => {
    e.preventDefault();
    spec.onPedia?.();
  };
  spec.wire?.(panel);
}

export function hidePanel() {
  const panel = panelEl();
  panel.hidden = true;
  // Clear after the exit fade (css/style.css, motion) so the panel does not empty itself while it leaves.
  setTimeout(() => { if (panel.hidden) panel.innerHTML = ""; }, 200);
  delete panel.dataset.kind;
  document.body.classList.remove("panel-open");
}

// Bottom-sheet swipe-down to close (mobile). Installed once.
export function installSheetSwipe(onClose) {
  const panel = panelEl();
  let start = null;
  panel.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "mouse" || !matchMedia("(max-width: 700px)").matches) return;
    // Only from the grip/head, or anywhere while the sheet is scrolled to the top.
    const fromHead = e.target.closest(".sheet-grip, .cp-head");
    if (!fromHead && panel.scrollTop > 0) return;
    if (e.target.closest("button, a, input")) return;
    start = { y: e.clientY, id: e.pointerId, dy: 0, head: !!fromHead };
  });
  panel.addEventListener("pointermove", (e) => {
    if (!start || e.pointerId !== start.id) return;
    start.dy = Math.max(0, e.clientY - start.y);
    if (start.dy > 6 && (start.head || panel.scrollTop <= 0)) {
      panel.classList.add("dragging-sheet");
      panel.style.transform = `translateY(${start.dy}px)`;
    }
  });
  const end = (e) => {
    if (!start || e.pointerId !== start.id) return;
    const dy = start.dy;
    start = null;
    panel.classList.remove("dragging-sheet");
    panel.style.transform = "";
    if (dy > 80) onClose();
  };
  panel.addEventListener("pointerup", end);
  panel.addEventListener("pointercancel", end);
}
