// The Almanac (Almanak): what every number means and exactly where it comes from.
import { resolveTables } from "../terrain.js";
import { esc } from "../format.js";
import { parseHex, luminance } from "../color.js";
import { icon, glyph } from "./icon.js";

const COVER_ICON = { forest_deciduous: "l-forest", forest_evergreen: "l-forest", forest_mixed: "l-forest", cropland: "l-farmland", pasture: "l-farmland", urban: "l-developed" };
// Glyph colour that reads on a resource medallion (dark on light faces such as nuclear yellow or silver).
const inkOn = (hex) => {
  try { return /^#[0-9a-f]{6}$/i.test(hex || "") && luminance(parseHex(hex)) > 0.4 ? "#1c1710" : "#f8f0d8"; } catch { return "#f8f0d8"; }
};
const CATEGORY = { energy: "Energi", mineral: "Mineral", agri: "Pertanian" };
const num = (v, d = 0) => (Number.isFinite(v) ? v.toLocaleString("id-ID", { maximumFractionDigits: d }) : "—");
const yearOf = (text) => (String(text || "").match(/Data tahun (\d{4})/) || [])[1] || null;
// The years of one cities.json `social` indicator, e.g. "2025 (252), 2024 (65)"; null when no kab/kota has it.
function socialYears(cities, key) {
  const n = new Map();
  let have = 0;
  for (const c of cities || []) {
    const y = c?.social?.[key]?.year;
    if (y == null) continue;
    have++;
    n.set(y, (n.get(y) || 0) + 1);
  }
  if (!have) return null;
  const years = [...n].sort((a, b) => b[0] - a[0]).map(([y, k]) => (n.size > 1 ? `${y} (${k})` : `${y}`)).join(", ");
  return { years, have, total: (cities || []).length };
}

export function initPedia(data) {
  const modal = document.getElementById("pedia");
  const card = modal.querySelector(".modal-card");
  const nav = document.getElementById("pedia-nav");
  const body = document.getElementById("pedia-body");
  const srcName = (id) => data.sources?.find((s) => s.id === id)?.title || id || "";
  const nation = data.nation || {};
  const years = nation.years || {};
  // "(2024 angka sementara, 2025 angka sangat sementara)" from the PDRB vintage, when the data says so.
  const pdrbFlag = (String(nation.gdp_vintage || "").match(/\(([^()]*sementara[^()]*)\)/) || [])[1] || "";
  let restoreFocus = null;

  const h2 = (ic, fb, text) => `<h2>${icon(ic, fb, { size: 24 })}<span>${esc(text)}</span></h2>`;
  const grid = data.world.grid;
  const hexKm2 = (3 * Math.sqrt(3) / 2) * grid.radius ** 2;
  const proj = data.world.projection || {};

  // Every indicator with its year(s), read from the data files.
  function vintageRows() {
    const rows = [
      // Population after the 2020 census is BPS's projection (SP2020-based), not a count.
      ["Penduduk", years.population, "BPS WebAPI", years.population > 2020 ? "proyeksi BPS (berbasis SP2020)" : ""],
      ["PDRB dan hasil (Pangan, Produksi, Emas, Sains, Budaya)", nation.gdp_year || years.gdp, "BPS, PDRB kab/kota", pdrbFlag],
      ["Pertumbuhan ekonomi (PDRB ADHK)", (data.cities?.find((c) => c.growth_years)?.growth_years || []).join("→"), "BPS, PDRB kab/kota", pdrbFlag],
      ["Pekerja menurut lapangan usaha", years.jobs, "BPS, Sakernas", ""],
      ["Tingkat pengangguran terbuka", years.unemployment, "BPS, Sakernas", ""],
    ];
    for (const l of data.lenses?.lenses || []) {
      if (["density", "pdrb_per_capita", "growth", "tpt"].includes(l.id)) continue;
      rows.push([l.name, yearOf(l.description), srcName(l.source), l.id === "wage" ? "nilai 2026 untuk pekerja baru" : ""]);
    }
    for (const [key, name] of [["aps_16_18", "APS 16–18 (hanya panel)"], ["literacy", "Angka melek huruf (hanya panel)"]]) {
      const sy = socialYears(data.cities, key);
      rows.push([name, sy ? sy.years : "—", srcName("education"), sy ? `${sy.have} dari ${sy.total} kab/kota` : "tidak ada data"]);
    }
    return rows;
  }

  const pages = {
    "Tentang peta ini": () => `
      ${h2("pedia", "📖", "Tentang peta ini")}
      <p>Ini Indonesia yang nyata, digambar seperti peta permainan strategi. Tidak ada yang dikarang: setiap heksagon,
      kab/kota dan angka berasal dari data publik, yang tercantum di <i>Sumber</i>.</p>
      <h4>Cara membuatnya</h4>
      <p>Indonesia diproyeksikan dengan proyeksi silinder sama-luas (CEA, meridian tengah ${esc(num(proj.lon0 ?? 118))}°BT)
      lalu dipotong menjadi ${grid.cols}×${grid.rows} heksagon, masing-masing ${num(grid.radius * 2)} km dari sudut ke sudut
      (sekitar ${num(hexKm2)} km²). Setiap heksagon milik provinsi dan kab/kota di bawah pusatnya. Medan berasal dari sampel
      ketinggian di dalam heksagon.</p>
      <p><b>Kota</b> di peta adalah ${(data.cities || []).length || 514} kabupaten dan kota BPS. Angkanya mencakup seluruh wilayah
      kab/kota, bukan hanya pusat kotanya. Kotabaru (6302) adalah kabupaten meski BPS menamainya "Kota Baru".</p>
      <h4>Kontrol</h4>
      <p>Seret atau tombol panah / WASD untuk menggeser · gulir, +/– atau klik ganda untuk memperbesar · klik kab/kota atau
      provinsi untuk membukanya · / atau ⌘K untuk mencari · L untuk berganti lensa · R untuk menampilkan atau menyembunyikan
      sumber daya · ? untuk semua pintasan · Esc untuk menutup.</p>
      <p>Bilah alamat selalu berisi tautan ke tampilan ini (lensa, pilihan dan posisi); gunakan <i>Bagikan</i> untuk
      menyalinnya atau mengunduh gambar.</p>`,
    Hasil: () => `
      ${h2("y-production", "⚙️", "Hasil")}
      <p>Kelima hasil adalah nama permainan untuk angka nyata: <b>porsi PDRB menurut lapangan usaha</b>, atas dasar harga
      berlaku (ADHB), rupiah per tahun, dihitung di tempat produksi terjadi. Bukan jumlah pekerja.</p>
      <table>${nation.yields.map((y) => `<tr><td class="ic" style="color:${esc(y.color)}">${glyph(y, 26)}</td><td><b style="color:${esc(y.color)}">${esc(y.label)}${
        y.key === "gold" ? " = PDRB total" : ` = ${esc((y.letters || []).map((l) => l.split("").join("+")).join("+"))}`}</b><br>${esc(y.description)}</td></tr>`).join("")}</table>
      <p>Jadi: Pangan = A, Produksi = B+C+F, Emas = total PDRB, Sains = J+M+N, Budaya = R+S+T+U. Lapangan usaha lain
      (D, E, G–I, K, L, O, P, Q) hanya masuk ke Emas.</p>
      <p>Tahun PDRB: ${esc(String(nation.gdp_year || years.gdp || "—"))}${pdrbFlag ? ` (${esc(pdrbFlag)})` : ""}. Sumber:
      ${esc(nation.gdp_vintage || "")}.</p>
      <h4>Total nasional</h4>
      <p>BPS tidak menerbitkan total nasional pada tabel PDRB kab/kota ini, jadi PDRB nasional dan pertumbuhan nasional
      kosong (<i>tidak ada total resmi</i>). Angka itu tidak pernah dijumlahkan dari provinsi atau kab/kota.</p>
      <h4>Kesejahteraan</h4>
      <p><b>Pengangguran</b> = penganggur ÷ angkatan kerja (TPT, Sakernas). <b>Upah minimum</b> adalah UMK kab/kota; bila
      kab/kota tidak punya UMK, dipakai UMP provinsinya dan diberi label "UMP". Ini nilai 2026 untuk pekerja baru,
      bukan rata-rata upah sebenarnya.</p>`,
    Provinsi: () => `
      ${h2("terrain", "🗺️", "Provinsi")}
      <p>Klik heksagon daratan tanpa kab/kota untuk membuka provinsinya. Angka provinsi adalah baris provinsi resmi BPS
      (${esc(nation.vintage || "")}${nation.gdp_vintage ? `; PDRB dari ${esc(nation.gdp_vintage)}` : ""}), bukan jumlah
      kab/kotanya.</p>
      <p><b>Peringkat</b> ("#3 dari 38") membandingkan ${(data.states || []).length || 38} provinsi; 1 yang terbesar.
      Peringkat kab/kota dihitung di antara ${(data.cities || []).length || 514} kab/kota, dan di dalam provinsinya.</p>
      ${data.states ? "" : `<p class="muted">Build data ini tidak punya states.json, jadi panel provinsi hanya menampilkan nama dan kab/kota.</p>`}`,
    Medan: () => {
      const t = data.w?.tables || resolveTables(data.world.tables);
      const hasCover = Array.isArray(data.world.cover);
      const row = (x) => `<tr><td class="nm">${(x.colors || [x.color]).filter(Boolean).map((c) => `<span class="swatch" style="background:${esc(c)}"></span>`).join("")}${
        COVER_ICON[x.key] ? icon(COVER_ICON[x.key], "", { size: 15 }) + " " : ""}<b>${esc(x.name)}</b></td><td>${esc(x.rule || "")}</td></tr>`;
      // Pasture never occurs (hidden); same-named classes (the three forests) become one row with all their swatches.
      const cover = [];
      for (const x of t.cover.filter((c) => c.id > 0 && c.key !== "pasture")) {
        const prev = cover.find((c) => c.name === x.name);
        if (prev) prev.colors.push(x.color);
        else cover.push({ ...x, colors: [x.color] });
      }
      const coverNote = data.world.tables?.notes?.cover;
      return `
      ${h2("terrain", "🗺️", "Medan")}
      <p>Setiap heksagon merata-ratakan sampel ketinggian ETOPO1 di dalamnya. Relief berasal dari rata-rata ketinggian dan
      kekasaran (simpangan baku) sampel itu; bayangan berasal dari beda ketinggian dengan heksagon tetangga, disinari dari
      barat laut.</p>
      <h4>${icon("l-forest", "🌲", { size: 16 })} Tutupan lahan</h4>
      ${hasCover
        ? `<p>Warna dasar heksagon adalah kelompok tutupan lahan utamanya (MODIS, 2023): kelompok terbesar di antara sampel
           daratan di dalamnya. Simbol kecil menunjukkan campurannya: pohon mengikuti porsi hutan, sedangkan petak sawah,
           alang-alang, semak dan rumput menandai pertanian, rawa, semak belukar dan savana/padang rumput.</p>
           ${coverNote ? `<p class="muted">${esc(coverNote.split("\n\n")[0])}</p>` : ""}
           <table>${cover.map(row).join("")}</table>`
        : `<p class="muted">Build data ini belum punya lapisan tutupan lahan; daratan diwarnai menurut ketinggian.</p>`}
      <h4>Relief</h4>
      <table>${t.relief.map(row).join("")}</table>
      <h4>${icon("r-hydro", "💧", { size: 16 })} Perairan</h4>
      <table>${t.water.filter((x) => x.id > 0).map(row).join("")}</table>
      <h4>Di luar perbatasan</h4>
      <p class="muted">Daratan negara tetangga (Malaysia, Brunei, Timor-Leste, Papua Nugini, Singapura, Filipina, Australia)
      digambar di bawah kabut tipis: hanya sebagai konteks, tidak dipetakan rinci.</p>`;
    },
    Lensa: () => `
      ${h2("layers", "▤", "Lensa")}
      <p>Lensa mewarnai ulang peta menurut satu ukuran kab/kota. Setiap heksagon disampel di 7 titik; nilainya adalah
      rata-rata nilai kab/kota di bawah titik-titik itu (titik tanpa data dilewati, semua kosong = kosong). Kab/kota kecil yang
      tidak pernah memegang titik terbanyak di heksagon mana pun (kota kecil, kabupaten kepulauan) menampilkan nilainya
      sendiri di heksagon miliknya. Setiap kab/kota memakai nilai terbarunya; tahun lensa adalah yang terbaru di antaranya.</p>
      <p>Legenda menunjukkan berapa heksagon pada setiap nilai. Arahkan atau seret di atasnya untuk hanya menampilkan rentang
      itu di peta.</p>
      <p><b>APS 16–18</b> dan <b>angka melek huruf</b> tidak dijadikan lensa karena cakupannya di bawah 90% kab/kota;
      keduanya hanya tampil di panel kab/kota, dan yang kosong tertulis "tidak ada data".</p>
      ${(data.lenses.groups || [{ id: null, name: "" }]).map((g) => {
        const ls = data.lenses.lenses.filter((l) => !g.id || l.group === g.id);
        if (!ls.length) return "";
        return `${g.name ? `<h3 class="grp">${icon(`g-${g.id}`, "", { size: 16 })} ${esc(g.name)}</h3>` : ""}${ls.map((l) => `
          <div class="lens-entry"><div class="le-ic">${glyph(l, 26)}</div><div>
          <h4>${esc(l.name)}</h4><p>${esc(l.description)}${l.note ? `<br>${esc(l.note)}` : ""}<br>
          <i class="le-ramp" style="background:linear-gradient(90deg, ${(l.ramp || []).map(esc).join(",")})"></i>
          <span class="muted">Skala: ${l.scale === "log" ? "logaritmik" : "linear"}, ${num(l.domain[0], 3)}–${num(l.domain[1], 3)} ${esc(l.unit)}${
            l.higher_is === "good" ? " · makin tinggi makin baik" : l.higher_is === "bad" ? " · makin tinggi makin buruk" : ""}${l.source ? " · " + esc(srcName(l.source)) : ""}</span></p></div></div>`).join("")}`;
      }).join("")}`,
    "Sumber daya": () => {
      const r = data.resources;
      if (!r?.types?.length) return `${h2("resources", "⛏️", "Sumber daya")}<p class="muted">Build data ini tidak punya lapisan sumber daya.</p>`;
      const count = new Map();
      for (const it of r.items || []) count.set(it.type, (count.get(it.type) || 0) + 1);
      const cats = [...new Set(r.types.map((t) => t.category || "other"))];
      return `
      ${h2("resources", "⛏️", "Sumber daya")}
      <p>Sumber daya menandai pembangkit listrik besar di heksagon tempatnya berada. Hanya pembangkit dari WRI Global Power
      Plant Database di atas ambang ukuran yang dipetakan; ambang tiap jenis ada di deskripsinya. Saat diperkecil, heksagon
      menampilkan sumber daya peringkat tertinggi; perbesar untuk melihat lebih banyak. Tekan <b>R</b> untuk menampilkan atau
      menyembunyikannya.</p>
      ${r.summary?.note ? `<p class="muted">${esc(r.summary.note)}</p>` : ""}
      ${cats.map((c) => `<h4>${esc(CATEGORY[c] || c)}</h4><table class="res-table">
        <tr><th></th><th>Jenis</th><th>Yang dihitung</th><th>Lokasi</th></tr>
        ${r.types.filter((t) => (t.category || "other") === c).map((t) => `<tr>
          <td class="ic"><span class="res-ic" style="background:${esc(t.color || "#24384f")};color:${inkOn(t.color)}">${glyph(t, 20)}</span></td>
          <td class="nm"><b>${esc(t.name)}</b>${t.unit ? `<br><span class="muted">nilai dalam ${esc(t.unit)}</span>` : ""}</td>
          <td>${esc(t.description || "")}<br><span class="muted">Sumber: ${esc(srcName(t.source))}</span></td>
          <td class="num">${count.get(t.id) || 0}</td></tr>`).join("")}</table>`).join("")}
      <h4>Belum dipetakan</h4>
      <p>Tambang (batubara, nikel, emas, tembaga…) serta ladang minyak dan gas belum ada di peta: itu pekerjaan berikutnya.
      GPPD v1.3 tidak memuat pembangkit surya atau angin di Indonesia. Satu baris GPPD bisa berarti satu kompleks:
      PLTU Paiton tercatat sebagai satu baris 5.355 MW.</p>`;
    },
    "Membaca peta dengan jujur": () => `
      ${h2("pedia", "📖", "Membaca peta dengan jujur")}
      <p>Peta ini digambar agar menyenangkan, tetapi angkanya nyata, jadi perlu tahu di mana metafora permainan berhenti:</p>
      <ul>
        <li><b>Hasil adalah porsi PDRB.</b> Pangan, Produksi, Emas, Sains dan Budaya adalah PDRB lapangan usaha tertentu
        (lihat <i>Hasil</i>), dalam rupiah, dihitung di tempat produksi, bukan di tempat pekerjanya tinggal.</li>
        <li><b>Posisi bersifat skematis.</b> Satu heksagon sekitar ${num(hexKm2)} km² dan mewakili wilayah yang ditutupinya.
        Kab/kota diletakkan di titik representatif wilayahnya, bukan di alamat kantor bupati atau wali kota.</li>
        <li><b>Spanduk kota kecil dipindahkan.</b> Setiap kab/kota butuh heksagon sendiri. Kab/kota besar memilih lebih dulu;
        kota kecil yang heksagonnya sudah terpakai pindah ke heksagon daratan bebas terdekat (dalam 6 cincin, provinsi sendiri
        lebih dulu), atau ke heksagon laut bila tidak ada.</li>
        <li><b>Data yang hilang tetap hilang:</b> kosong, tidak pernah 0. Peta menulis "tidak ada data" atau "—". Total
        nasional yang tidak diterbitkan BPS tidak dijumlahkan sendiri.</li>
        <li><b>Tahunnya campuran.</b> Setiap indikator memakai tahun terbaru yang tersedia, jadi satu panel bisa mencampur
        PDRB ${esc(String(nation.gdp_year || years.gdp || ""))}, penduduk ${esc(String(years.population || ""))} dan upah minimum 2026.
        ${pdrbFlag ? `PDRB ${esc(pdrbFlag)}, jadi masih bisa direvisi.` : ""}</li>
      </ul>
      <h4>Tahun setiap indikator</h4>
      <table><tr><th>Indikator</th><th>Tahun</th><th>Sumber</th><th>Catatan</th></tr>
      ${vintageRows().map(([n, y, s, note]) => `<tr><td>${esc(n)}</td><td class="num">${esc(String(y ?? "—"))}</td><td>${esc(s || "")}</td><td class="muted">${esc(note || "")}</td></tr>`).join("")}</table>
      <p class="muted">PDRB ditandai angka sementara dan penduduk ditandai proyeksi; indikator lain ditampilkan sesuai terbitan BPS.</p>`,
    Sumber: () => `
      ${h2("pedia", "📖", "Sumber")}
      <p>Kode program berasal dari <a href="https://karpathy.ai/usaciv/" target="_blank" rel="noopener">usaciv</a> karya Andrej Karpathy (lisensi MIT). Kode sumber proyek ini ada di <a href="https://github.com/mahardhitama/indonesia-civ" target="_blank" rel="noopener">GitHub</a>. Data: BPS, geoBoundaries (CC BY 3.0 IGO),
      WRI Global Power Plant Database (CC BY 4.0), Natural Earth (domain publik), NOAA ETOPO1 dan tutupan lahan MODIS
      melalui NASA GIBS.</p>
      ${data.sources.map((s) => `
        <h4>${esc(s.title)}</h4>
        <p>${esc(s.description)}<br>
        <span class="muted">${esc(s.publisher)} · ${esc(s.license)}${s.vintage ? " · " + esc(s.vintage) : ""}${s.homepage ? ` ·
        <a href="${esc(s.homepage)}" target="_blank" rel="noopener">beranda</a>` : ""}</span></p>
        <table>${(s.files || []).map((f) => `<tr><td><code>${esc(f.url)}</code></td><td class="muted" style="white-space:nowrap">${esc((f.retrieved || "").slice(0, 10))}<br>${num((f.bytes || 0) / 1e6, 1)} MB</td></tr>`).join("")}</table>`).join("")}`,
  };

  const show = (name) => {
    if (!pages[name]) name = "Tentang peta ini";
    body.innerHTML = pages[name]();
    body.scrollTop = 0;
    nav.querySelectorAll("button").forEach((b) => {
      const on = b.dataset.page === name;
      b.classList.toggle("active", on);
      b.setAttribute("aria-current", on ? "page" : "false");
    });
  };
  nav.innerHTML = `<div class="hd">Almanak</div>` + Object.keys(pages).map((p) => `<button data-page="${esc(p)}">${esc(p)}</button>`).join("");
  nav.onclick = (e) => {
    const b = e.target.closest("button[data-page]");
    if (b) show(b.dataset.page);
  };
  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restoreFocus && document.contains(restoreFocus)) restoreFocus.focus();
    restoreFocus = null;
  };
  modal.onclick = (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) close();
  };
  // Keep Tab inside the dialog.
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    const f = [...card.querySelectorAll("button, a[href], [tabindex]:not([tabindex='-1'])")].filter((x) => x.offsetParent);
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });

  return {
    open(page = "Tentang peta ini") {
      if (modal.hidden) restoreFocus = document.activeElement;
      show(page);
      modal.hidden = false;
      (nav.querySelector("button.active") || card.querySelector("[data-close]"))?.focus();
    },
    close,
    get isOpen() {
      return !modal.hidden;
    },
  };
}
