// Number formats in Bahasa Indonesia (id-ID): decimal comma, dot thousands, suffixes rb / jt / M / T, "Rp".
const num = (v, d) => v.toLocaleString("id-ID", { maximumFractionDigits: d });

export function compact(n) {
  if (n == null || Number.isNaN(n)) return "—";
  const a = Math.abs(n);
  if (a >= 1e12) return num(n / 1e12, a >= 1e13 ? 1 : 2) + " T";
  if (a >= 1e9) return num(n / 1e9, a >= 1e11 ? 0 : 1) + " M";
  if (a >= 1e6) return num(n / 1e6, a >= 1e8 ? 0 : 1) + " jt";
  if (a >= 1e3) return num(n / 1e3, a >= 1e5 ? 0 : 1) + " rb";
  return String(Math.round(n));
}

export const money = (n) => (n == null ? "—" : "Rp " + compact(n));
export const dollars = (n) => (n == null ? "—" : "Rp " + Math.round(n).toLocaleString("id-ID"));
export const int = (n) => (n == null ? "—" : Math.round(n).toLocaleString("id-ID"));
export const pct = (x, d = 1) =>
  x == null ? "—" : (x * 100).toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d }) + "%";

export function yieldValue(y, v) {
  return y.unit === "idr" ? money(v) : compact(v);
}

export function popShort(n) {
  if (n == null) return "—";
  if (n >= 1e7) return Math.round(n / 1e6) + " jt";
  if (n >= 1e6) return num(n / 1e6, 1) + " jt";
  return Math.round(n / 1e3) + " rb";
}

export const esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
