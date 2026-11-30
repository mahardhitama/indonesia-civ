// City View data model: everything the city screen and its map layer show, derived from cities.json,
// nation.json, states.json, lenses.json, world.json and resources.json. Pure functions over app.data / app.w (no DOM).

// BPS lapangan usaha → short label and medallion colour; the icon is icons.js i-<key>.
export const INDUSTRY = {
  pertanian: { short: "Pertanian", color: "#4f7a2a" },
  pertambangan: { short: "Pertambangan", color: "#6a5038" },
  industri: { short: "Industri", color: "#9a5a22" },
  listrik_gas: { short: "Listrik & gas", color: "#2a5f86" },
  air_limbah: { short: "Air & limbah", color: "#2a5f86" },
  konstruksi: { short: "Konstruksi", color: "#8a5426" },
  perdagangan: { short: "Perdagangan", color: "#8a6a1e" },
  transportasi: { short: "Transportasi", color: "#3d5f73" },
  akomodasi: { short: "Akomodasi & makan", color: "#6e3a5e" },
  informasi: { short: "Informasi", color: "#25557e" },
  keuangan: { short: "Keuangan", color: "#7a6420" },
  real_estat: { short: "Real estat", color: "#6b4a2f" },
  jasa_perusahaan: { short: "Jasa perusahaan", color: "#2b4f8a" },
  pemerintahan: { short: "Pemerintahan", color: "#3a5a4a" },
  pendidikan: { short: "Pendidikan", color: "#2a3f7a" },
  kesehatan: { short: "Kesehatan", color: "#7a2f2f" },
  jasa_lainnya: { short: "Jasa lainnya", color: "#5b3a7e" },
  jasa: { short: "Jasa", color: "#4b5a68" },
};
export const industryIcon = (k) => `i-${k}`;

// Land-use groups shown as a hex's "tile yield" (world.json pct keys → group). Cover ids give the map colour.
export const LAND = [
  { key: "built", label: "Permukiman", icon: "l-developed", cover: 9, keys: ["developed"] },
  { key: "farm", label: "Lahan pertanian", icon: "l-farmland", cover: 7, keys: ["crop", "pasture"] },
  { key: "forest", label: "Hutan", icon: "l-forest", cover: 3, keys: ["forest"] },
  { key: "open", label: "Lahan terbuka", icon: null, cover: 4, keys: ["grass", "shrub", "wetland"] },
];

const sum = (o) => Object.values(o || {}).reduce((a, v) => a + (Number.isFinite(v) ? v : 0), 0);
const HEX_AREA = (R) => (3 * Math.sqrt(3) / 2) * R * R; // km² of one hex

/** Workers by field (BPS Sakernas: pertanian / industri / jasa) with location quotients vs the province. */
export function jobIndustries(city, nation, prov) {
  const total = city.employed || sum(city.jobs) || 1;
  const pTotal = prov?.employed || sum(prov?.jobs) || 0;
  return Object.entries(city.jobs || {})
    .filter(([, v]) => Number.isFinite(v) && v > 0)
    .map(([key, jobs]) => {
      const share = jobs / total;
      const refShare = pTotal ? (prov.jobs?.[key] || 0) / pTotal : 0;
      return {
        key, jobs, share, refShare, lq: refShare > 0 ? share / refShare : null,
        label: nation.industries?.[key] || key, short: INDUSTRY[key]?.short || key,
        color: INDUSTRY[key]?.color || "#3a4a5e", icon: industryIcon(key),
      };
    })
    .sort((a, b) => b.jobs - a.jobs);
}

/** PDRB by lapangan usaha (BPS, ADHB) with shares and location quotients vs the province's PDRB shares. */
export function gdpIndustries(city, nation, prov) {
  const g = city.gdp_by_industry;
  if (!g) return [];
  const pg = prov?.gdp_by_industry || {};
  // Shares of the whole PDRB (BPS's published total), not of the listed sectors only.
  const total = Number.isFinite(city.gdp) && city.gdp > 0 ? city.gdp : sum(g) || 1;
  const pTotal = Number.isFinite(prov?.gdp) && prov.gdp > 0 ? prov.gdp : 0;
  return Object.entries(g)
    .filter(([, v]) => Number.isFinite(v) && v > 0)
    .map(([key, value]) => {
      const share = value / total, refShare = pTotal ? (pg[key] || 0) / pTotal : 0;
      return {
        key, value, share, refShare, lq: refShare > 0 ? share / refShare : null,
        label: nation.gdp_industries?.[key] || key, letter: nation.gdp_letters?.[key] || "",
        short: INDUSTRY[key]?.short || key, color: INDUSTRY[key]?.color || "#3a4a5e", icon: industryIcon(key),
      };
    })
    .sort((a, b) => b.value - a.value);
}

function landOf(w, cell) {
  if (!w.pct) return null;
  let best = null, tot = 0;
  for (const g of LAND) {
    const v = g.keys.reduce((a, k) => a + (w.pct[k]?.[cell] || 0), 0);
    tot += v;
    if (!best || v > best.share) best = { ...g, share: v };
  }
  if (!best || tot <= 0) return null;
  return { ...best, share: best.share / 100 };
}

/**
 * Everything the City View shows for one city.
 * Per footprint hex: estimated residents (lens "density" value × hex area: an estimate, not a count) and the
 * dominant land-use group with its share of the hex's land.
 */
export function buildModel(app, city) {
  const { w } = app;
  const { nation, cities, resources, lenses } = app.data;
  const grid = w.grid;
  const N = cities.length;
  const owner = w.raw.owner;
  const stateIdx = city.cell != null ? owner[city.cell] : -1;
  const stateRGB = w.stateColor[stateIdx] || [201, 164, 92];

  const footprint = (Array.isArray(city.footprint) && city.footprint.length ? city.footprint : [city.cell])
    .filter((c) => c != null && c >= 0);
  const mask = new Set(footprint);

  // Power plants of the kab/kota (resources.json items whose cbsa is this kab/kota id), biggest first per type.
  const items = resources?.items || [];
  const typeById = new Map((resources?.types || []).map((t) => [t.id, t]));
  const sites = [];
  items.forEach((it, index) => {
    if (it.cbsa === city.id) sites.push({ item: it, index, type: typeById.get(it.type) || null });
  });
  const catRank = { energy: 0, mineral: 1, agri: 2 };
  sites.sort((a, b) => (catRank[a.type?.category] ?? 3) - (catRank[b.type?.category] ?? 3)
    || (b.item.value ?? 0) - (a.item.value ?? 0));
  const siteCells = new Map(); // cell -> [site]
  for (const s of sites) {
    if (s.item.cell == null) continue;
    if (!siteCells.has(s.item.cell)) siteCells.set(s.item.cell, []);
    siteCells.get(s.item.cell).push(s);
  }

  // Per-hex tile yields.
  const density = lenses?.lenses?.find((l) => l.id === "density");
  const area = HEX_AREA(grid.R);
  const tiles = footprint.map((cell) => {
    const d = density?.values?.[cell];
    return {
      cell, x: grid.cx(cell), y: grid.cy(cell),
      residents: Number.isFinite(d) ? d * area : null,
      land: landOf(w, cell),
      isCity: cell === city.cell,
    };
  });

  // Workers by field and PDRB by lapangan usaha, compared with the province (BPS publishes no national total).
  const prov = stateIdx >= 0 ? app.data.states?.[stateIdx] || null : null;
  const inds = jobIndustries(city, nation, prov);
  const gdpInds = gdpIndustries(city, nation, prov);

  // Bounding box of the footprint (km).
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const c of footprint) {
    const x = grid.cx(c), y = grid.cy(c);
    x0 = Math.min(x0, x - grid.R); x1 = Math.max(x1, x + grid.R);
    y0 = Math.min(y0, y - grid.R); y1 = Math.max(y1, y + grid.R);
  }

  const peers = (city.peers || []).map((id) => app.cityById.get(id)).filter(Boolean);
  const states = (city.states || []).map((abbr) => {
    const i = w.raw.states.findIndex((s) => s.abbr === abbr);
    return { abbr, index: i, name: i >= 0 ? (app.data.states?.[i]?.name || w.raw.states[i].name) : abbr };
  });
  const residentsSum = tiles.reduce((a, t) => a + (t.residents || 0), 0);

  return {
    city, N, nation, stateIdx, hexArea: area, stateRGB, states, footprint, mask, tiles, residentsSum,
    sites, siteCells, inds, gdpInds, prov, placed: [], inCity: [], // placed / inCity: no district plaques here
    bbox: Number.isFinite(x0) ? { x0, y0, x1, y1 } : null,
    peers,
  };
}

/** How many cities have a non-null rank for this key (the "of N"). */
export function rankCount(cities, key) {
  let n = 0;
  for (const c of cities) if (c.ranks?.[key] != null) n++;
  return n;
}

/** A resource value with its unit, short ("3,9 GW", "660 MW"). */
export function resourceValue(item, type, compact) {
  const v = item.value;
  if (!Number.isFinite(v)) return "";
  const u = type?.unit || "";
  if (u === "MW") return v >= 1000 ? `${(v / 1000).toLocaleString("id-ID", { maximumFractionDigits: v >= 10000 ? 0 : 1 })} GW` : `${Math.round(v)} MW`;
  return `${compact(v)} ${u}`.trim();
}
