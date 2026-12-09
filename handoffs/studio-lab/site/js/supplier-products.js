// Store product -> studio product (render recipe), and the layer option a store
// product sets on the other layers. Pure: no DOM, no three.js, importable by node --test.
//
// Reads the Missoula store catalog (catalog/suppliers/missoula-products.json, built from the public Home Depot
// prices of handoffs/suppliers-mt). The file has one record per Home Depot item with a `prices` map for the three
// Montana stores; `expandCatalog` turns it into one record per store (`hd-<item>@<store number>`), so the rest of
// the studio keeps working with `product.store`, `product.price` and `product.stock`. No Sioux Falls price exists here.
// Colors come with `hex`, `palette`, `colorSource`, `colorCheck` and `pbr` on color entries and
// `hex`, `palette`, `colorSource` on the product (its listed color). A product without them draws in neutral gray,
// marked "color not sampled".

import { hashString, hexToRgb, rgbToHex, slugify } from './util.js';

export const STORE_IDS = ['homedepot-3102', 'homedepot-3106', 'homedepot-3105'];
const STORE_SHORT = { 'homedepot-3102': 'Home Depot Missoula', 'homedepot-3106': 'Home Depot Helena', 'homedepot-3105': 'Home Depot Kalispell' };
/** '#3102' for 'homedepot-3102'. */
export const storeNumber = (storeId) => String(storeId || '').split('-')[1] || '';
/** The expanded id of a base product at a store: 'hd-123' at 'homedepot-3102' -> 'hd-123@3102'. */
export const storeProductId = (baseId, storeId) => `${baseId}@${storeNumber(storeId)}`;

/** Slots of a job: the layer ids that take a store product, plus `valley`. */
export const SLOTS = ['covering', 'ridgeCap', 'starter', 'underlayment', 'iceWater', 'dripEdge', 'ridgeVent', 'valley'];

/** Drawn for a product whose color was not sampled. Unknown is shown as unknown. */
export const NEUTRAL = '#808080';

/**
 * The raw Missoula file -> the catalog the studio uses: { stores, storeOrder, label, suggested, products }, one product
 * record per store. Each record is the shared product plus `store`, `baseId`, `price` ({ shelf, per, was, bulk: { q, p }, fa }),
 * `stock` ({ inStock, qty } when the store showed it) and `availability`. A store that does not list the item has no record.
 */
export function expandCatalog(raw) {
  if (!raw || !Array.isArray(raw.products)) return null;
  const products = [];
  for (const b of raw.products) {
    const { prices, ...shared } = b;
    for (const store of raw.storeOrder || STORE_IDS) {
      const pr = prices?.[store];
      if (!pr) continue;
      const { shelf, per, was, bulk, fa, av, st, ver } = pr;
      const price = { per: per || 'each' };
      if (shelf != null) price.shelf = shelf;
      if (was != null) price.was = was;
      if (bulk) price.bulk = { q: bulk.q, p: bulk.p };
      if (fa) price.fa = fa;
      const rec = { ...shared, id: storeProductId(b.id, store), baseId: b.id, store, price, availability: av ?? null };
      if (st) rec.stock = { inStock: st.inStock ?? null, qty: st.qty ?? null };
      if (ver) rec.verified = ver;
      products.push(rec);
    }
  }
  return { version: raw.version, region: raw.region, generated: raw.generated, storeOrder: raw.storeOrder || STORE_IDS, label: raw.label, stores: raw.stores, suggested: raw.suggested, nails: raw.nails || {}, products };
}


/** Covering kinds whose hip and ridge cap and starter follow the shingle's brand (asphalt shingles). */
export const BRAND_FOLLOW_KINDS = new Set(['architectural', 'threeTab']);
const normBrand = (b) => String(b || '').trim().toLowerCase();

/**
 * Owner rule: hip and ridge cap and starter match the shingle's brand (manufacturer system warranty).
 * The same-brand product for `slot` ('ridgeCap' | 'starter') at the shingle's store, or null when the shingle is not an
 * asphalt shingle, has no brand, or the store has no priced same-brand product with a stated length.
 * Ridge cap: same colour as the shingle first (or the cap's colour name in the shingle's name), then in stock, then
 * lowest $ per foot. Starter: in stock, then lowest $ per foot. Same ranking as build_site_catalog.py.
 */
export function brandMatch(catalog, shingle, slot) {
  if (!shingle || !BRAND_FOLLOW_KINDS.has(shingle.kind) || !normBrand(shingle.brand)) return null;
  const kind = slot === 'ridgeCap' ? 'shingleCap' : slot === 'starter' ? 'starter' : null;
  if (!kind) return null;
  const brand = normBrand(shingle.brand);
  const colour = String(defaultColor(shingle) || '').toLowerCase();
  const name = String(shingle.name || '').toLowerCase();
  let best = null, bestKey = null;
  for (const p of catalog?.products || []) {
    const lf = p.coverage?.lf;
    if (p.store !== shingle.store || p.layer !== slot || p.kind !== kind || normBrand(p.brand) !== brand || p.price?.shelf == null || !(lf > 0)) continue;
    const cap = String(p.color || '').toLowerCase();
    const sameColour = slot === 'ridgeCap' && !!cap && (cap === colour || (!colour && name.includes(cap)));
    const key = [sameColour ? 0 : 1, p.stock?.inStock ? 0 : 1, Math.round((p.price.shelf / lf) * 1e4) / 1e4, String(p.name || '')];
    if (!best || cmpKey(key, bestKey) < 0) { best = p; bestKey = key; }
  }
  return best;
}
const cmpKey = (a, b) => { for (let i = 0; i < a.length; i++) { if (a[i] < b[i]) return -1; if (a[i] > b[i]) return 1; } return 0; };

/** The product with this id, or null. */
export function findProduct(catalog, productId) {
  return (catalog?.products || []).find((p) => p.id === productId) || null;
}

/**
 * The suggested choice for every slot and store: { slot: { storeId: Choice | null } },
 * Choice = { productId, color, source: 'suggested', sub? }. `sub` ({ for, why }) marks a substitute: the product the
 * old suggestion named is not carried at this store (or has no online price) and this is the closest priced equivalent.
 * A product missing from the catalog gives null.
 */
export function suggestedSelections(catalog) {
  const byId = new Map((catalog?.products || []).map((p) => [p.id, p]));
  const out = {};
  for (const slot of SLOTS) {
    out[slot] = {};
    for (const store of STORE_IDS) {
      const s = catalog?.suggested?.[store]?.[slot];
      const sp = s?.id ? byId.get(storeProductId(s.id, store)) : null;
      out[slot][store] = sp ? { productId: sp.id, color: defaultColor(sp), source: 'suggested', ...(s.sub ? { sub: s.sub } : {}) } : null;
    }
  }
  return out;
}

/** "Home Depot Missoula" (the catalog's store name for any other store). */
export function storeName(storeId, catalog = null) {
  return STORE_SHORT[storeId] || catalog?.stores?.[storeId]?.name || storeId || '';
}

/** The product's listed color name: `color`, else the only color entry's name, else null. */
export function defaultColor(sp) {
  if (sp?.color != null) return sp.color;
  return sp?.colors?.length === 1 ? (sp.colors[0].name ?? null) : null;
}

const isHex = (h) => typeof h === 'string' && /^#[0-9a-f]{6}$/i.test(h);
const defined = (o) => Object.fromEntries(Object.entries(o || {}).filter(([, v]) => v != null));
const norm = (s) => String(s ?? '').trim().toLowerCase();

/**
 * The color entry for a color name, with the product-level hex / palette filled in for its
 * listed color: { name, hex?, palette?, colorSource?, colorCheck?, pbr? }.
 */
export function colorEntry(sp, colorName = defaultColor(sp)) {
  const list = sp?.colors || [];
  const name = colorName ?? null;
  const e = list.find((c) => (c.name ?? null) === name) || (name != null ? list.find((c) => norm(c.name) === norm(name)) : null);
  const listed = name === (defaultColor(sp) ?? null) || (name != null && norm(name) === norm(defaultColor(sp)));
  const fromProduct = listed ? defined({ hex: sp.hex, palette: sp.palette, colorSource: sp.colorSource, colorCheck: sp.colorCheck }) : {};
  const out = { ...fromProduct, ...defined(e), name };
  const pbr = e?.pbr ?? sp?.pbr;
  if (pbr) out.pbr = pbr; else delete out.pbr;
  if (!isHex(out.hex)) delete out.hex; else out.hex = out.hex.toLowerCase();
  return out;
}

const luma = (hex) => { const [r, g, b] = hexToRgb(hex); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };

/** Four shades around one color (same rule as `shadesOf` in layers.js, which needs three.js). */
export function shadesOf(hex) {
  const c = hexToRgb(hex);
  return [rgbToHex(c), rgbToHex(c.map((x) => x * 0.78)), rgbToHex(c.map((x) => Math.min(255, x * 1.18))), rgbToHex(c.map((x) => x * 0.62))];
}

/**
 * Texture palette for a color entry: its sampled palette (largest cluster first) when it has
 * 3 or more colors, else shades of its hex. For asphalt, a palette whose luma range is under 20
 * is too flat to read as a laminate, so shades of the hex are used instead.
 */
export function paletteFor(entry, { asphalt = false } = {}) {
  const hex = isHex(entry?.hex) ? entry.hex.toLowerCase() : NEUTRAL;
  const pal = (Array.isArray(entry?.palette) ? entry.palette : []).filter(isHex).map((h) => h.toLowerCase()).slice(0, 4);
  if (pal.length >= 3) {
    if (!asphalt) return pal;
    const l = pal.map(luma);
    // asphalt: pull each sampled color 40% toward the product color, so blends read as one roof from a distance
    if (Math.max(...l) - Math.min(...l) >= 20) return pal.map((h) => mixHex(h, hex, 0.4));
  }
  return shadesOf(hex);
}

/** Mix two #rrggbb colors: t = 0 gives a, t = 1 gives b. */
export function mixHex(a, b, t) {
  const c = (h, i) => parseInt(h.slice(1 + 2 * i, 3 + 2 * i), 16);
  return '#' + [0, 1, 2].map((i) => Math.round(c(a, i) + (c(b, i) - c(a, i)) * t).toString(16).padStart(2, '0')).join('');
}

/** Texture seed for a product: always the same look for the same product. */
export const seedFor = (sp) => (hashString(String(sp.id)) % 97) + 1;

const GENERIC = /\b(?:algae resistant|architectural|laminated|laminate|3-tab|three-tab|roofing|roof|shingles?|steel|panels?|hip (?:and|&) ridge|ridge cap|ridge vent|starter|synthetic|underlayment|ice (?:and|&) water|drip edge|valley|shakes?)\b/gi;
const MEASURE = /(?:\b\d[\d.,/-]*\s*(?:lin\.?\s*ft\.?|sq\.?\s*ft\.?|ft\.?|in\.?|"|'|’|”|′|″)\s*(?:[WLH]\b\s*)?(?:x\s*)?)+/gi;
const PACK = /\b\d+\s*-?\s*(?:pcs?|pack|pk|pieces?)\b/gi;
const hasOwnWord = (s) => /[a-z0-9]{2,}/i.test(s.replace(GENERIC, ' '));

/** Short product line name for cards and labels, e.g. "TruDefinition Duration", "Timberline HDZ", "Designer Premium Pro-Rib". */
export function shortName(sp) {
  let t = String(sp?.name || '').replace(/^"+|"+$/g, '').replace(/""/g, '"');
  t = t.replace(/[®™©]/g, '').replace(/\([^)]*\)/g, ' ').replace(MEASURE, ' ').replace(PACK, ' ').replace(/\s+/g, ' ').trim();
  const color = defaultColor(sp);
  if (color) t = t.replace(new RegExp(`\\b${color.replace(/[.*+?^${}()|[\]\\/]/g, '\\$&')}\\b`, 'i'), ' ').replace(/\s+/g, ' ').trim();
  // drop a leading brand ("Owens Corning"), unless that leaves only generic words ("Premium Pro-Rib" is the line)
  if (sp?.brand && norm(t).startsWith(norm(sp.brand) + ' ') && hasOwnWord(t.slice(sp.brand.length))) t = t.slice(sp.brand.length).trim();
  // cut at the first generic word that follows at least one word of the product's own
  for (const m of t.matchAll(GENERIC)) {
    const head = t.slice(0, m.index);
    if (head.trim().length >= 6 && hasOwnWord(head)) { t = head; break; }
  }
  t = t.replace(/[\s,;:\-–]+$/, '').trim();
  if (t.length > 40) t = t.slice(0, 40).replace(/\s+\S*$/, '');
  return t || String(sp?.name || sp?.id || '').slice(0, 40);
}

/** The exploded-view label line for a store product: "Duration, Sierra Gray · Menards". */
export function specFor(sp, colorName = defaultColor(sp), catalog = null) {
  return `${shortName(sp)}${colorName ? `, ${colorName}` : ''} · ${storeName(sp.store, catalog)}`;
}

/** Cedar exposure from the piece length: 16" -> 5, 18" -> 7.5 (shakes) or 5.5 (shingles), 24" -> 10. */
function cedarExposure(sp) {
  const L = sp.size?.lengthIn;
  if (!L) return null;
  if (L <= 16.5) return 5;
  if (L <= 20) return /shake/i.test(sp.name || '') ? 7.5 : 5.5;
  return 10;
}

/**
 * A store covering as a studio product, in the shape `applyProduct()` takes:
 * { id, name, supplier, category, exposureIn?, procedural: { kind, palette | color, exposureIn?, seed, ...sizes },
 *   pbr, hex, store: { id, productId, color, url }, approx: [notes shown on the card] }.
 */
export function toStudioProduct(sp, colorName = defaultColor(sp), catalog = null) {
  const entry = colorEntry(sp, colorName);
  const hex = entry.hex || null;
  const approx = [];
  if (!hex) approx.push('color not sampled');
  else if (entry.colorSource === 'name') approx.push('color from its name, not from a photo');
  if (entry.colorCheck?.includes('name-mismatch')) approx.push('sampled color may not match its name');
  const seed = seedFor(sp);
  const size = sp.size || {};
  let category, exposureIn, procedural;
  const asShingle = (kind, exp, { asphalt = true } = {}) => {
    category = 'shingle'; exposureIn = exp;
    procedural = { kind, palette: paletteFor(entry, { asphalt }), exposureIn: exp, seed };
  };
  const asMetal = (kind, sizes) => {
    category = 'metal';
    procedural = { kind, color: hex || NEUTRAL, seed, ...sizes };
  };
  switch (sp.kind) {
    case 'architectural': {
      asShingle('architectural', size.exposureIn || 5.625);
      if (/atlas/i.test(`${sp.brand || ''} ${sp.name || ''}`) && exposureIn === 6) approx.push('exposure 6 in. from the Menards table, not confirmed on the Atlas sheet');
      break;
    }
    case 'threeTab':
      asShingle('threeTab', size.exposureIn || 5);
      break;
    case 'cedar':
    case 'undercourse': {
      const exp = cedarExposure(sp);
      asShingle('cedarShake', exp || 7.5, { asphalt: false });
      category = 'shake';
      if (!exp) approx.push('exposure assumed 7.5 in.: the store does not give the length');
      break;
    }
    case 'proRib':
      asMetal('ribbedPanel', { coverIn: 36, ribSpacingIn: size.ribSpacingIn || 9, ribHeightIn: size.ribHeightIn || 0.75, minorRibs: 2 });
      break;
    case 'proSnap':
    case 'standingSeam':
      asMetal('standingSeam', { panelIn: 16, ...(size.ribHeightIn ? { seamIn: size.ribHeightIn } : {}) });
      if (sp.kind === 'standingSeam') approx.push('seam spacing assumed 16 in.: the store does not state it');
      break;
    case 'corrugated':
      asMetal('corrugatedPanel', { pitchIn: 2.67, depthIn: 0.5 });
      approx.push('corrugation 2.67 in. x 0.5 in. is the common profile, not store data');
      break;
    case 'panel':
      asMetal('ribbedPanel', { coverIn: 36, ribSpacingIn: 9, ribHeightIn: 0.75, minorRibs: 2 });
      approx.push('profile assumed: the store does not state it');
      break;
    case 'stoneCoated':
      asShingle('architectural', 13.3);
      approx.push('drawn as a granule course; real panel profile is later');
      break;
    default:
      asShingle('architectural', size.exposureIn || 5.625);
      approx.push('drawn as an architectural shingle: no recipe for this product type');
  }
  const product = {
    id: `${sp.id}::${slugify(colorName ?? 'listed')}`,
    name: colorName ? `${shortName(sp)}, ${colorName}` : shortName(sp),
    supplier: storeName(sp.store, catalog),
    category,
    ...(exposureIn ? { exposureIn } : {}),
    procedural,
    pbr: entry.pbr || null,
    hex,
    store: { id: sp.store, productId: sp.id, color: colorName ?? null, url: sp.url || null },
    approx,
  };
  return product;
}

/**
 * What a store product changes on the other layers, as layer option key -> value
 * (pass each to `layers.setOption(key, value)`). Empty when the 3D view does not change.
 *   ridgeCap: { capPalette, capColor } (the other one null); dripEdge: { dripEdge: { id, label, color, metal } };
 *   underlayment: { underlayment: 'felt30' | 'syn-gray' | 'syn-blue' | 'syn-black' }; iceWater: { iceWater: 'granular' | 'smooth' }.
 */
export function layerOptionFor(sp, colorName = defaultColor(sp)) {
  const entry = colorEntry(sp, colorName);
  const hex = entry.hex || null;
  const words = `${sp.name || ''} ${colorName || ''}`;
  switch (sp.layer) {
    case 'ridgeCap':
      return sp.kind === 'metalCap' ? { capColor: hex || NEUTRAL, capPalette: null } : { capPalette: paletteFor(entry, { asphalt: true }), capColor: null };
    case 'dripEdge':
      return { dripEdge: { id: sp.id, label: colorName ? `${shortName(sp)}, ${colorName}` : shortName(sp), color: hex || NEUTRAL, metal: entry.pbr?.metallic ?? 0.3 } };
    case 'underlayment':
      if (sp.kind === 'felt') return { underlayment: 'felt30' };
      return { underlayment: /\bblue\b/i.test(words) ? 'syn-blue' : /\bblack\b/i.test(words) ? 'syn-black' : 'syn-gray' };
    case 'iceWater':
      return { iceWater: /granul|mineral/i.test(sp.name || '') ? 'granular' : 'smooth' };
    default:
      return {}; // starter, ridge vent, valley (and the covering, which goes through toStudioProduct)
  }
}
