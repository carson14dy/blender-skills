// Solar estimate arithmetic: scale PVWatts v8's per-kW monthly output (lab/data/pvwatts-<house>.json, built by
// scripts/sun/pvwatts.py) to a chosen system size, add the planning ranges, and apply the terrain horizon and any
// near-field shading. No DOM, so node can test it (scripts/sun/test_pv.mjs). PVWatts itself (its transposition, module
// temperature, inverter and loss models) runs at build time at NREL; nothing here re-implements it.
//
// Everything is an ESTIMATE. The ranges are PVWatts' typical accuracy as the project plan states it (about +-10 % for a
// year of output, +-30 % for a single month): a planning range, not a guarantee. No dollars and no payback anywhere.

export const RANGE = { annual: 0.10, monthly: 0.30 };
export const PANEL_W_PER_M2 = 190; // assumption: about 19 % efficient modules, so 1 kW of panels covers 5.3 m2 (edit if your panel differs)
export const COVER_FRACTION = 0.6; // assumption: panels cover 60 % of a face (setbacks, vents, chimneys, edges)
export const M2_PER_FT2 = 0.09290304;
export const DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];

/** kW of panels that cover `fraction` of a face of `areaFt2` square feet of roof. */
export const defaultKw = (areaFt2, fraction = COVER_FRACTION, wPerM2 = PANEL_W_PER_M2) => (areaFt2 * M2_PER_FT2 * fraction * wPerM2) / 1000;
export const kwFromPanelFt2 = (ft2, wPerM2 = PANEL_W_PER_M2) => (ft2 * M2_PER_FT2 * wPerM2) / 1000;
export const panelFt2FromKw = (kw, wPerM2 = PANEL_W_PER_M2) => (kw * 1000) / wPerM2 / M2_PER_FT2;

/**
 * Output of one face.
 * @param perKw   PVWatts AC kWh per kW for each month (12 numbers)
 * @param kw      nameplate DC kW of panels on the face
 * @param factor  optional [12] multiplier for the terrain horizon and near-field shading (1 = none)
 * @returns {{monthly:number[], monthlyLo:number[], monthlyHi:number[], annual:number, annualLo:number, annualHi:number}}
 */
export function estimate({ perKw, kw, factor = null }) {
  const monthly = perKw.map((v, m) => v * kw * (factor ? factor[m] : 1));
  const annual = monthly.reduce((a, b) => a + b, 0);
  return {
    monthly, monthlyLo: monthly.map((v) => v * (1 - RANGE.monthly)), monthlyHi: monthly.map((v) => v * (1 + RANGE.monthly)),
    annual, annualLo: annual * (1 - RANGE.annual), annualHi: annual * (1 + RANGE.annual),
  };
}

/** Sum of several faces. The same ranges apply to the sum (errors are not assumed to cancel). */
export function total(parts) {
  const monthly = Array.from({ length: 12 }, (_, m) => parts.reduce((s, p) => s + p.monthly[m], 0));
  const annual = monthly.reduce((a, b) => a + b, 0);
  return { monthly, monthlyLo: monthly.map((v) => v * (1 - RANGE.monthly)), monthlyHi: monthly.map((v) => v * (1 + RANGE.monthly)), annual, annualLo: annual * (1 - RANGE.annual), annualHi: annual * (1 + RANGE.annual) };
}

/** The PVWatts entry for a roof face, matched by orientation (the roof model may have changed since the file was built). */
export function matchFace(face, pvFaces, tolDeg = 1.5) {
  const d = (a, b) => Math.abs(((a - b + 540) % 360) - 180);
  let best = null, bd = Infinity;
  for (const p of pvFaces || []) {
    const dist = Math.max(Math.abs(p.tiltDeg - face.tiltDeg), d(p.azDeg, face.azDeg) * (face.tiltDeg < 1 ? 0 : 1));
    if (dist < bd) { bd = dist; best = p; }
  }
  return bd <= tolDeg ? best : null;
}

/** Round to the nearest 10 kWh (no false precision on an estimate). */
export const round10 = (x) => Math.round(x / 10) * 10;
