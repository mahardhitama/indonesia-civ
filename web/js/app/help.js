// Keyboard & mouse cheat-sheet.
import { icon } from "../ui/icon.js";

const isMac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || "");
const MOD = isMac ? "⌘" : "Ctrl";

const ROWS = [
  ["Bergerak", [
    [["Seret", "←↑→↓", "WASD"], "Geser peta"],
    [["Gulir", "+", "–"], "Perbesar dan perkecil"],
    [["Klik ganda"], "Perbesar satu titik"],
    [["Dua jari"], "Cubit untuk zoom, seret untuk geser (layar sentuh)"],
    [["Peta mini"], "Klik atau seret untuk melompat"],
  ]],
  ["Jelajahi", [
    [["Klik kab/kota"], "Buka panel kab/kota"],
    [["Klik daratan"], "Buka provinsinya"],
    [["/", `${MOD} K`], "Cari kab/kota dan provinsi"],
    [["L", "Shift L"], "Lensa berikutnya / sebelumnya"],
    [["Legenda"], "Arahkan atau seret skala untuk hanya menampilkan rentang itu"],
    [["R"], "Tampilkan atau sembunyikan sumber daya"],
  ]],
  ["Panel", [
    [["?"], "Bantuan ini"],
    [["Esc"], "Tutup bantuan, pencarian, Almanak, lalu panel"],
  ]],
];

export function initHelp() {
  const modal = document.getElementById("help");
  if (!modal) return { open() {}, close() {}, get isOpen() { return false; } };
  const card = modal.querySelector(".help-card");
  let restore = null;
  card.innerHTML = `
    <button class="icon-btn help-close" data-close aria-label="Tutup bantuan">${icon("close", "✕", { size: 13 })}</button>
    <h2 id="help-title">${icon("help", "?", { size: 22 })}<span>Kontrol</span></h2>
    <div class="help-cols">${ROWS.map(([title, rows]) => `
      <section><h3>${title}</h3>${rows.map(([keys, what]) => `
        <div class="help-row"><span class="keys">${keys.map((k) => `<kbd>${k}</kbd>`).join("")}</span><span>${what}</span></div>`).join("")}
      </section>`).join("")}</div>
    <p class="help-foot">Setiap angka berasal dari data publik: buka <b>Almanak</b> untuk sumbernya.
      Tautan di bilah alamat selalu membuka kembali tampilan ini.
      Kode sumber: <a href="indonesia-civ-source.zip" download>indonesia-civ-source.zip</a> (MIT; jalankan dengan uv, lihat README-nya).
      Diadaptasi dari <a href="https://karpathy.ai/usaciv/" target="_blank" rel="noopener">usaciv</a> karya Andrej Karpathy.</p>`;

  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restore && document.contains(restore)) restore.focus();
    restore = null;
  };
  modal.addEventListener("click", (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) close();
  });
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    e.preventDefault(); // the only focusable control is the close button
    card.querySelector("[data-close]").focus();
  });

  return {
    open() {
      if (!modal.hidden) return;
      restore = document.activeElement;
      modal.hidden = false;
      card.querySelector("[data-close]").focus();
    },
    close,
    toggle() { modal.hidden ? this.open() : close(); },
    get isOpen() { return !modal.hidden; },
  };
}
