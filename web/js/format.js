// Number formats in Bahasa Indonesia (id-ID): decimal comma, dot thousands, suffixes rb / jt / M / T, "Rp".
const num = (v, d) => v.toLocaleString("id-ID", { maximumFractionDigits: d });

// [unit, suffix, decimals for |n| in that unit]
const UNITS = [[1e12, "T", (a) => (a >= 1e13 ? 1 : 2)], [1e9, "M", (a) => (a >= 1e11 ? 0 : 1)],
  [1e6, "jt", (a) => (a >= 1e8 ? 0 : 1)], [1e3, "rb", (a) => (a >= 1e5 ? 0 : 1)]];

export function compact(n) {
  if (n == null || Number.isNaN(n)) return "—";
  const a = Math.abs(n);
  const i = UNITS.findIndex(([u]) => a >= u);
  if (i < 0) return Math.round(n) === 1000 ? "1 rb" : String(Math.round(n));
  const [u, suf, dig] = UNITS[i];
  const d = dig(a), p = 10 ** d;
  // A value that rounds to 1000 of its unit reads as 1 of the next one ("1 M", not "1.000 jt").
  if (i > 0 && Math.round((a / u) * p) / p >= 1000) return num(Math.sign(n) * (a / UNITS[i - 1][0]), UNITS[i - 1][2](a)) + " " + UNITS[i - 1][1];
  return num(n / u, d) + " " + suf;
}

export const money = (n) => (n == null ? "—" : (n < 0 ? "-Rp " : "Rp ") + compact(Math.abs(n)));
export const dollars = (n) => (n == null ? "—" : (n < 0 ? "-Rp " : "Rp ") + Math.round(Math.abs(n)).toLocaleString("id-ID"));
export const int = (n) => (n == null ? "—" : Math.round(n).toLocaleString("id-ID"));
export const pct = (x, d = 1) =>
  x == null ? "—" : (x * 100).toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d }) + "%";

export function yieldValue(y, v) {
  return y.unit === "idr" ? money(v) : compact(v);
}

export function popShort(n) {
  if (n == null) return "—";
  if (n >= 9.95e6) return Math.round(n / 1e6) + " jt";
  if (n >= 999.5e3) return num(n / 1e6, 1) + " jt"; // 999.600 reads "1 jt", not "1000 rb"
  return Math.round(n / 1e3) + " rb";
}

export const esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
