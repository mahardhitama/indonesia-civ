import { css } from "../color.js";
import { esc } from "../format.js";
import { isCapital } from "../world.js";
import { yieldGrid, welfare, education, industries, gdpRow, popLine, growthSpan, showPanel, hidePanel } from "./infoPanel.js";

/**
 * ctx: {w, nation, states (states.json or null), onClose, onPedia, onState(stateIndex)}
 */
export function openCityPanel(city, ctx) {
  const { w, nation } = ctx;
  const n = nation.nation;
  const owner = city.cell != null ? w.raw.owner[city.cell] : -1;
  const col = css(w.stateColor[owner] || [190, 190, 190]);
  const prov = owner >= 0 ? ctx.states?.[owner] || null : null;

  // The city's province as a link to its panel.
  const states = (city.states || [])
    .map((abbr) => ({ abbr, i: w.raw.states.findIndex((s) => s.abbr === abbr) }))
    .map(({ abbr, i }) => (i >= 0 && ctx.onState
      ? `<button class="chip" data-state="${i}" title="Buka ${esc(w.raw.states[i].name)}">${esc(abbr)}</button>`
      : `<span class="chip">${esc(abbr)}</span>`))
    .join("");

  // BPS names some kabupaten like a kota (6302 "Kota Baru" is Kabupaten Kotabaru): the kind comes from `full`.
  const kind = /^Kota /.test(city.full || "") ? "Kota" : "Kabupaten";
  const nat = nation.vintage ? esc(nation.vintage) : "BPS";

  showPanel({
    kind: "city",
    kindLabel: kind,
    stripe: col,
    title: city.name,
    titleHtml: `${isCapital(city) ? `<span class="cap" title="Ibu kota negara">★</span> ` : ""}${esc(city.name)}`,
    sub: `${esc(city.full || "")}${city.province_capital ? " · Ibu kota provinsi" : ""}${states ? `<div class="chips">${states}</div>` : ""}`,
    headExtra: popLine(city, growthSpan(city)),
    sections: [
      { title: "Hasil · porsi PDRB", html: `<div class="yield-grid">${yieldGrid(nation, city.yields)}</div>` },
      { title: "Ekonomi &amp; kesejahteraan", html: gdpRow(city) + welfare(city, n) },
      city.social && { title: "Pendidikan", html: education(city, n) },
      { title: "Pekerja menurut lapangan usaha", html: industries(city, nation, 0, prov) },
    ],
    foot: `Sumber: BPS (${nat})${nation.gdp_vintage ? `; PDRB: ${esc(nation.gdp_vintage)}` : ""}; upah minimum: keputusan gubernur 2026.
      Hijau ×N = pangsa pekerja di lapangan usaha ini N× pangsa provinsinya.`,
    onClose: ctx.onClose,
    onPedia: ctx.onPedia,
    wire(panel) {
      panel.querySelectorAll("[data-state]").forEach((b) => (b.onclick = () => ctx.onState(+b.dataset.state)));
    },
  });
}

export const closeCityPanel = hidePanel;
