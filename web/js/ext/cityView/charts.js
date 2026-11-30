// Small inline chart pieces for the city screen (no libraries). All return HTML strings.

/** A thin horizontal bar (0..1) in a colour; optional tick (0..1) for a reference such as the province's share. */
export function bar(frac, color, tick = null) {
  const f = Math.max(0, Math.min(1, frac || 0));
  return `<div class="cv-bar"><i style="width:${(f * 100).toFixed(1)}%;background:${color}"></i>${
    tick != null ? `<b style="left:${(Math.max(0, Math.min(1, tick)) * 100).toFixed(1)}%" title="Pangsa provinsi"></b>` : ""}</div>`;
}
