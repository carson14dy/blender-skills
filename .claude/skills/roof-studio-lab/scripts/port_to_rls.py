#!/usr/bin/env python3
"""Port the Missoula house project and its measurement tiers into a copy of the Roof Layer Studio artifact files.

    python3 port_to_rls.py --rls RLS_DIR --lab SITE --out OUT_DIR

RLS_DIR is a folder with the published files of Roof Layer Studio (Artifact read, every path). It is read, never changed.
SITE is the Roof Studio Lab site (handoffs/studio-lab/site). OUT_DIR is a new folder: RLS_DIR copied, then patched.

Why a script of anchored edits and not a copy of files: Roof Layer Studio has things the Lab does not (the rooftop solar designer,
the Sioux Falls store catalog, a second measured project) and the Lab has things it does not (measure.js: tier labels, field
confirm, the price lock; the Missoula price layer). Neither contains the other. Every edit below states the exact text it
replaces and the script stops when that text is not found, so a changed RLS cannot be patched by accident. Nothing of RLS is
removed: the 1601 S Discovery and the other RLS projects, the solar designer, the Sioux Falls catalog and its prices stay as they are.

What is added to RLS:
  files        js/measure.js, css/measure.css, catalog/suppliers/missoula-products.json, houses/missoula-house*, and the report,
               media slots and body slot of the house project
  houses/index.json   RLS's own entries unchanged, the house entry appended (`region: "missoula"`)
  index.html   the measure bar, tier chip and field-confirm pane (closed until asked); measure.css
  js           per-region store lists (Sioux Falls stays the default region), expandCatalog, the Missoula List and price lock,
               measure hooks in app.js, the house body, Renders link, project-file `measure` key
Nothing here is committed to git except this script: the RLS files stay in the scratch folder.
"""
import argparse
import json
import os
import shutil
import sys


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def write(p, s):
    with open(p, "w", encoding="utf-8") as f:
        f.write(s)


class Patcher:
    def __init__(self, root):
        self.root = root
        self.log = []

    def file(self, rel):
        return os.path.join(self.root, rel)

    def sub(self, rel, old, new, count=1, why=""):
        p = self.file(rel)
        s = read(p)
        n = s.count(old)
        if n != count:
            raise SystemExit("ANCHOR MISMATCH in %s: expected %d x %r, found %d" % (rel, count, old[:90], n))
        write(p, s.replace(old, new))
        self.log.append((rel, why or old[:60].replace("\n", " ")))

    def append(self, rel, text, why=""):
        write(self.file(rel), read(self.file(rel)) + text)
        self.log.append((rel, why or "appended"))


def copy_lab_files(out, lab):
    """New files from the Lab site: they exist in no RLS file."""
    pairs = [("js/measure.js", "js/measure.js"), ("js/legacy-names.js", "js/legacy-names.js"), ("css/measure.css", "css/measure.css"),
             ("catalog/suppliers/missoula-products.json", "catalog/suppliers/missoula-products.json"),
             ("houses/missoula-house.gltf.json", "houses/missoula-house.gltf.json")]
    for src, dst in pairs:
        os.makedirs(os.path.dirname(os.path.join(out, dst)), exist_ok=True)
        shutil.copy(os.path.join(lab, src), os.path.join(out, dst))
    shutil.copytree(os.path.join(lab, "houses", "missoula-house"), os.path.join(out, "houses", "missoula-house"), dirs_exist_ok=True)


def merge_index(out, lab):
    """RLS's houses/index.json kept entry by entry (byte-identical dicts); the house entry appended."""
    ri = json.load(open(os.path.join(out, "houses", "index.json"), encoding="utf-8"))
    li = json.load(open(os.path.join(lab, "houses", "index.json"), encoding="utf-8"))
    house = next(h for h in li["houses"] if h["id"] == "missoula-house")
    house = dict(house, region="missoula")
    legacy = set(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "house_wording.json"), encoding="utf-8")).get("legacyIds", []))
    ri["houses"] = [h for h in ri["houses"] if h["id"] != "missoula-house" and h["id"] not in legacy] + [house]   # an RLS that already holds the house under its old id: that entry is replaced
    with open(os.path.join(out, "houses", "index.json"), "w", encoding="utf-8") as f:
        json.dump(ri, f, indent=2, ensure_ascii=False)
    return [h["id"] for h in ri["houses"]]


def patch_html_css(P):
    # --- index.html: measure chrome (ids the lab's measure.js writes to), measure.css, no skeleton line
    s = read(P.file("index.html"))
    i = s.find("<title>")
    if s.startswith("<!doctype html>") and i > 0:
        s = s[i:].rstrip()
        if s.endswith("</body></html>"):
            s = s[:-len("</body></html>")].rstrip() + "\n"
        write(P.file("index.html"), s)      # the host adds <!doctype><html><head><body></body></html>; the lab's index.html is the bare body
        P.log.append(("index.html", "page body only: leading <!doctype><html><head> skeleton and closing </body></html> removed (the host adds them)"))
    P.sub("index.html", '<link rel="stylesheet" href="css/suppliers.css">', '<link rel="stylesheet" href="css/suppliers.css">\n<link rel="stylesheet" href="css/measure.css">', why="measure.css")
    P.sub("index.html", '      <div class="chip hide-sm" id="chipMeasure">', '      <div class="chip" id="chipTier" hidden></div>\n      <div class="chip hide-sm" id="chipMeasure">', why="tier chip")
    P.sub("index.html", '    <div class="tabs" role="tablist">', '    <div id="measureBar" class="measure-bar" hidden aria-live="polite"></div>\n    <div class="tabs" role="tablist">', why="desk-estimate banner")
    P.sub("index.html", '<div class="pane" data-pane="list" hidden><div id="quotePane" class="sf"></div></div>',
          '<div class="pane" data-pane="list" hidden><div id="measurePane" class="mf-wrap" hidden></div><div id="quotePane" class="sf"></div></div>', why="field-confirm pane")
    # --- suppliers.css: the Missoula list's tags and nail hints (the lab's own lines)
    P.append("css/suppliers.css", """
/* Home Depot Missoula list: substitute and bulk tags, nail references */
.sf-tag.t-substitute { border-style: dashed; border-color: var(--caution); color: var(--caution); }
.sf-tag.t-bulk-price { border-color: var(--ok); color: var(--ok); }
.sf-nailref { display: grid; gap: 4px; margin-top: 6px; }
.sf-nailrow { font-size: 12.5px; margin: 0; overflow-wrap: anywhere; }
.sf-nailrow a { color: var(--accent); font-weight: 600; }
""", why="Missoula list css")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rls", required=True)
    ap.add_argument("--lab", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if os.path.exists(a.out):
        raise SystemExit("%s exists: give a new folder" % a.out)
    shutil.copytree(a.rls, a.out)
    copy_lab_files(a.out, a.lab)
    ids = merge_index(a.out, a.lab)
    P = Patcher(a.out)
    patch_html_css(P)
    for mod in PATCH_STEPS:
        mod(P, a.lab)
    print("projects in index.json:", ids)
    for rel, why in P.log:
        print("  %-28s %s" % (rel, why))
    return 0


PATCH_STEPS = []   # js patches, added below


# ---------------------------------------------------------------------------
# js: quote.js. The Lab's quote.js is RLS's plus the Missoula rules (bulk tier, substitutes, not-measured lines, low-slope
# underlayment, retail header); its store ids are Missoula's only. Take it, then give the store list back its Sioux Falls
# default and make the list of active stores settable per region.

def patch_quote(P, lab):
    write(P.file("js/quote.js"), read(os.path.join(lab, "js", "quote.js")))
    P.log.append(("js/quote.js", "the lab's quote rules (bulk tier, substitute, unmeasured, low slope, retail header) replace RLS's file; the edits below restore RLS behaviour"))
    P.sub("js/quote.js",
          """export const STORE_IDS = ['homedepot-3102', 'homedepot-3106', 'homedepot-3105'];
export const STORE_SHORT = { 'homedepot-3102': 'Home Depot Missoula', 'homedepot-3106': 'Home Depot Helena', 'homedepot-3105': 'Home Depot Kalispell' };
""",
          """/** Regions: the stores a job is priced from. Sioux Falls (RLS's own stores) is the default; a measured house with `region: "missoula"` uses the three
 *  Montana Home Depot stores. STORE_IDS is the active list (same array object, replaced in place by setActiveStores) so every importer sees the change. */
export const REGIONS = {
  'sioux-falls': ['menards-3064', 'homedepot-4301'],
  missoula: ['homedepot-3102', 'homedepot-3106', 'homedepot-3105'],
};
export const STORE_IDS = REGIONS['sioux-falls'].slice();
export const STORE_SHORT = { 'menards-3064': 'Menards', 'homedepot-4301': 'Home Depot', 'homedepot-3102': 'Home Depot Missoula', 'homedepot-3106': 'Home Depot Helena', 'homedepot-3105': 'Home Depot Kalispell' };
let activeRegion = 'sioux-falls';
export const regionOf = () => activeRegion;
export function setActiveRegion(id) {
  if (!REGIONS[id]) id = 'sioux-falls';
  activeRegion = id;
  STORE_IDS.splice(0, STORE_IDS.length, ...REGIONS[id]);
  return STORE_IDS;
}
""", why="region store lists")
    P.sub("js/quote.js", "export const HEADER = 'Retail shelf price. Contractor pricing usually lower. Estimate only.';",
          "export const HEADER = 'Internal estimate from store snapshots. Not a quote.';", why="RLS header text for the Sioux Falls list")
    P.sub("js/quote.js", "const UNKNOWN = {", "const UNKNOWN_SIOUX = {\n  noPrice: { why: 'no price: ask the store', setBy: 'the store (Browse Only item), or type a price' },\n  noPriceTyped: { why: 'no price: not in the store data', setBy: 'you: type the amount for this line' },\n};\nconst UNKNOWN = {", why="RLS wording kept for Sioux Falls")
    P.sub("js/quote.js", "const u = UNKNOWN[extra.typedLine && status === 'noPrice' ? 'noPriceTyped' : status] || {};",
          "const key = extra.typedLine && status === 'noPrice' ? 'noPriceTyped' : status;\n  const u = (activeRegion === 'sioux-falls' && UNKNOWN_SIOUX[key]) || UNKNOWN[key] || {};")
    P.sub("js/quote.js", "  const u = UNKNOWN[status] || {};\n  const qty = sq ? sq.qty : null;", "  const u = (activeRegion === 'sioux-falls' && UNKNOWN_SIOUX[status]) || UNKNOWN[status] || {};\n  const qty = sq ? sq.qty : null;")
    P.sub("js/quote.js", """  const caps = stores.map((s) => ({ s, cap: catalog?.stores?.[s]?.captured, again: catalog?.stores?.[s]?.rechecked })).filter((x) => x.cap);
  const text = `Fetched""", """  const caps = stores.map((s) => ({ s, cap: catalog?.stores?.[s]?.captured, again: catalog?.stores?.[s]?.rechecked })).filter((x) => x.cap);
  const sioux = activeRegion === 'sioux-falls';
  const text = sioux ? `Prices captured ${caps.map((x) => `${fmtDate(x.cap)} (${storeNames(catalog, stores)[x.s]})`).join(' and ')}. Re-capture before quoting.` : `Fetched""", why="RLS price-age wording for Sioux Falls")
    P.sub("js/quote.js", "const stores = only?.length ? only.slice() : catalog?.stores ? Object.keys(catalog.stores) : STORE_IDS.slice();",
          "const stores = only?.length ? only.slice() : STORE_IDS.slice();   // the active region's stores; a catalog that holds two regions must not list both", why="buildQuote stores")


PATCH_STEPS.append(patch_quote)


# ---------------------------------------------------------------------------
# js: supplier-products.js (store ids come from quote.js now; the Missoula catalog expands into one record per store and is
# merged into RLS's own catalog object, so a project in either region reads the same `catalog`) and materials-taxonomy.js.

def between(text, start, end, incl_end=True):
    i = text.index(start)
    j = text.index(end, i) + (len(end) if incl_end else 0)
    return text[i:j]


def patch_products(P, lab):
    lp = read(os.path.join(lab, "js", "supplier-products.js"))
    blkA = between(lp, "/** '#3102' for 'homedepot-3102'. */", "export const storeProductId = (baseId, storeId) => `${baseId}@${storeNumber(storeId)}`;\n")
    blkB = between(lp, "/**\n * The raw Missoula file -> the catalog the studio uses", "  return { version: raw.version, region: raw.region, generated: raw.generated, storeOrder: raw.storeOrder || STORE_IDS, label: raw.label, stores: raw.stores, suggested: raw.suggested, nails: raw.nails || {}, products };\n}\n")
    blkC = between(lp, "/** Covering kinds whose hip and ridge cap", "const cmpKey = (a, b) => { for (let i = 0; i < a.length; i++) { if (a[i] < b[i]) return -1; if (a[i] > b[i]) return 1; } return 0; };\n")
    # expandCatalog reads the raw file's own storeOrder; the default must be the Missoula region, not the active one
    blkB = blkB.replace("raw.storeOrder || STORE_IDS", "raw.storeOrder || REGIONS.missoula")
    P.sub("js/supplier-products.js",
          "export const STORE_IDS = ['menards-3064', 'homedepot-4301'];\nconst STORE_SHORT = { 'menards-3064': 'Menards', 'homedepot-4301': 'Home Depot' };\n",
          "import { STORE_IDS, STORE_SHORT, REGIONS } from './quote.js';\nexport { STORE_IDS };   // the active region's stores (quote.js setActiveRegion)\n" + blkA, why="store ids from quote.js")
    P.sub("js/supplier-products.js", "function deepFreeze(o) {", blkB + r"""
/**
 * RLS's own catalog (Sioux Falls: Menards #3064, Home Depot #4301) plus the expanded Missoula file, as one object: products and stores
 * of both regions, `suggested` and `nails` from the Missoula file. Which stores a job uses is the active region (quote.js), not the catalog.
 */
export function mergeCatalogs(base, missoulaRaw) {
  const m = expandCatalog(missoulaRaw);
  if (!base || !m) return base || m;
  return { ...base, stores: { ...base.stores, ...m.stores }, products: [...(base.products || []), ...m.products],
    suggested: { ...(base.suggested || {}), ...(m.suggested || {}) }, nails: { ...(base.nails || {}), ...(m.nails || {}) },
    regions: { missoula: { label: m.label, storeOrder: m.storeOrder, generated: m.generated } } };
}

""" + blkC + "\nfunction deepFreeze(o) {", why="expandCatalog, mergeCatalogs, brand rule")
    P.sub("js/supplier-products.js", "export function suggestedSelections(catalog) {", "export function suggestedSelections(catalog, stores = STORE_IDS) {")
    P.sub("js/supplier-products.js", """    for (const store of STORE_IDS) {
      const s = SUGGESTED[slot][store];
      const sp = byId.get(s.productId);
      out[slot][store] = sp ? { productId: sp.id, color: s.color ?? defaultColor(sp), source: 'suggested' } : null;
    }""", """    for (const store of stores) {
      const s = SUGGESTED[slot][store];
      if (s) {   // RLS's Sioux Falls basket
        const sp = byId.get(s.productId);
        out[slot][store] = sp ? { productId: sp.id, color: s.color ?? defaultColor(sp), source: 'suggested' } : null;
      } else {   // a Montana store: the Missoula file's own suggestion, with its substitute note
        const m = catalog?.suggested?.[store]?.[slot];
        const sp = m?.id ? byId.get(storeProductId(m.id, store)) : null;
        out[slot][store] = sp ? { productId: sp.id, color: defaultColor(sp), source: 'suggested', ...(m.sub ? { sub: m.sub } : {}) } : null;
      }
    }""", why="suggested basket per region")


def patch_taxonomy(P, lab):
    f = "js/materials-taxonomy.js"
    P.sub(f, "  { id: 'homedepot-4301', name: 'The Home Depot', sub: 'Store #4301', mono: 'HD', tone: '#3b4656' },\n",
          "  { id: 'homedepot-4301', name: 'The Home Depot', sub: 'Store #4301', mono: 'HD', tone: '#3b4656' },\n"
          "  { id: 'homedepot-3102', name: 'Home Depot Missoula', sub: 'Store #3102', mono: 'HD', tone: '#3b4656', region: 'missoula' },\n"
          "  { id: 'homedepot-3106', name: 'Home Depot Helena', sub: 'Store #3106', mono: 'HD', tone: '#3b4656', region: 'missoula' },\n"
          "  { id: 'homedepot-3105', name: 'Home Depot Kalispell', sub: 'Store #3105', mono: 'HD', tone: '#3b4656', region: 'missoula' },\n", why="Montana stores as suppliers")
    P.sub(f, "export const isStore = (supplier) => supplier === 'menards-3064' || supplier === 'homedepot-4301' || supplier === 'all';",
          "export const isStore = (supplier) => supplier === 'menards-3064' || /^homedepot-/.test(supplier || '') || supplier === 'all';")
    P.sub(f, "f.inStock && p.store === 'homedepot-4301' && !inStock(p)", "f.inStock && /^homedepot-/.test(p.store || '') && !inStock(p)")
    P.sub(f, "(p) => [[p.store, p.store === 'menards-3064' ? 'Menards' : 'Home Depot']]",
          "(p) => [[p.store, ({ 'menards-3064': 'Menards', 'homedepot-4301': 'Home Depot', 'homedepot-3102': 'Home Depot Missoula', 'homedepot-3106': 'Home Depot Helena', 'homedepot-3105': 'Home Depot Kalispell' })[p.store] || p.store]]")
    P.sub(f, "p.store === 'homedepot-4301' && ctx.inStock(p) ? 0 : 1", "/^homedepot-/.test(p.store || '') && ctx.inStock(p) ? 0 : 1")
    P.sub(f, "counts[k] = counts[k] || { 'menards-3064': 0, 'homedepot-4301': 0 };", "counts[k] = counts[k] || { 'menards-3064': 0, 'homedepot-4301': 0, 'homedepot-3102': 0, 'homedepot-3106': 0, 'homedepot-3105': 0 };")


PATCH_STEPS.append(patch_products)
PATCH_STEPS.append(patch_taxonomy)


# ---------------------------------------------------------------------------
# js: project-file.js. The house project keeps its field-confirm readings under `measure`; bulk tiers and fetch dates join the
# price snapshot; a project saved for either region opens (store ids are validated against every region, not the active one).

def patch_project_file(P, lab):
    f = "js/project-file.js"
    P.sub(f, "import { SLOTS, STORE_IDS, TYPED_LINES, fmtDate } from './quote.js';",
          "import { SLOTS, STORE_IDS, REGIONS, TYPED_LINES, fmtDate } from './quote.js';\nconst ALL_STORES = Object.values(REGIONS).flat();   // a project saved for either region opens in either")
    P.sub(f, "const ITEM_KEYS = ['name', 'shelf', 'per', 'startingAt', 'rebate', 'rebateThrough', 'coverage', 'pieceFt', 'packCount'];",
          "const ITEM_KEYS = ['name', 'shelf', 'per', 'startingAt', 'rebate', 'rebateThrough', 'coverage', 'pieceFt', 'packCount', 'bulk', 'fa'];")
    P.sub(f, "const COMPARE_KEYS = ['shelf', 'per', 'startingAt', 'rebate', 'coverage', 'pieceFt', 'packCount'];",
          "const COMPARE_KEYS = ['shelf', 'per', 'startingAt', 'rebate', 'coverage', 'pieceFt', 'packCount', 'bulk'];")
    P.sub(f, "rebateThrough: pr.rebateThrough ?? null, coverage: p.coverage ? { ...p.coverage } : null, pieceFt: p.pieceFt ?? null, packCount: p.packCount ?? null };",
          "rebateThrough: pr.rebateThrough ?? null, coverage: p.coverage ? { ...p.coverage } : null, pieceFt: p.pieceFt ?? null, packCount: p.packCount ?? null,\n    bulk: pr.bulk ? { ...pr.bulk } : null, fa: pr.fa ?? null };")
    P.sub(f, "roof = {}, measured = {}, catalog = null, quote = null, savedAt, today } = {}) {", "roof = {}, measured = {}, measure = null, catalog = null, quote = null, savedAt, today } = {}) {")
    P.sub(f, "    measured: roundDeep(measured),\n", "    measured: roundDeep(measured),\n    ...(measure ? { measure: roundDeep(measure) } : {}), // Missoula tier: the field-confirm readings (js/measure.js)\n")
    P.sub(f, "export function parseProject(text, { stores = STORE_IDS, slots = SLOTS } = {}) {", "export function parseProject(text, { stores = ALL_STORES, slots = SLOTS } = {}) {")
    P.sub(f, "export function jobFromProject(p, { stores = STORE_IDS, slots = SLOTS } = {}) {", "export function jobFromProject(p, { stores = ALL_STORES, slots = SLOTS } = {}) {")


PATCH_STEPS.append(patch_project_file)


# ---------------------------------------------------------------------------
# js: supplier-ui.js. RLS's file stays the base (solar designer, Sioux Falls two-store list, Materials browser). Added: the active
# region (which stores the Materials tab, the roof switch and the List use), the Lab's List section for a Montana store (price lock,
# quantity-only crew layout, value labels, not-measured lines, counted items, substitute and bulk tags, nail hints) and the brand rule.

def patch_supplier_ui(P, lab):
    f = "js/supplier-ui.js"
    ls = read(os.path.join(lab, "js", "supplier-ui.js"))
    a, b = "  function currentQuote() {", "  function buildProjectFile() {"
    labregion = ls[ls.index(a):ls.index(b)]
    rs = read(P.file(f))
    write(P.file(f), rs[:rs.index(a)] + labregion + rs[rs.index(b):])
    P.log.append((f, "List section (currentQuote .. fullTable) taken from the lab; the edits below restore the Sioux Falls two-store wording"))
    # --- restore RLS behaviour in that section when two stores are shown
    P.sub(f, "      el('div', { class: 'sf-ch' }, storeTag(quote.stores[0].id), c.priceSource === 'typed' ? tag('typed') : null),",
          "      el('div', { class: 'sf-ch' }, quote.stores.length > 1 ? el('span', { class: 'sf-store s-both' }, 'Both stores') : storeTag(quote.stores[0].id), c.priceSource === 'typed' ? tag('typed') : null),")
    P.sub(f, "(v) => { job().typed[l.slot] = v; job().dirty = true; refresh(); }, 'whole line'));", "(v) => { job().typed[l.slot] = v; job().dirty = true; refresh(); }, quote.stores.length > 1 ? 'whole line, both stores' : 'whole line'));")
    P.sub(f, "el('caption', { class: 'sf-vh' }, 'Materials list')", "el('caption', { class: 'sf-vh' }, quote.stores.length > 1 ? 'Materials list, both stores side by side' : 'Materials list')")
    P.sub(f, "el('colgroup', { class: 'g-hd' }", "el('colgroup', { class: `g-${s.id === MN ? 'mn' : 'hd'}` }")
    P.sub(f, "if (interactive && l.slot === 'nails') box.append(nailRefs(l, quote.stores[0].id));", "if (interactive && l.slot === 'nails' && regionOf() === 'missoula') box.append(nailRefs(l, quote.stores[0].id));", why="coil-nail price hints are the Missoula file's")
    P.sub(f, "return buildQuote({ q, job: job(), catalog, today, priceOverride: job().snapshot?.items || null, roofName: S.product?.name, stores: [job().shownStore] });",
          "return buildQuote({ q, job: job(), catalog, today, priceOverride: job().snapshot?.items || null, roofName: S.product?.name, stores: regionOf() === 'missoula' ? [job().shownStore] : STORE_IDS.slice() });",
          why="Missoula: one store at a time; Sioux Falls: both stores side by side as in RLS")
    P.sub(f, "ctx.glbName() !== p.house.fileName", "ctx.glbName() !== resolveFileName(p.house.fileName)", why="a project saved under the old model file name")
    P.sub(f, "import { buildProject,", "import { resolveFileName } from './legacy-names.js';\nimport { buildProject,")
    # --- imports and constants
    P.sub(f, "fmtMoney, fmtDate, LINE_LABELS, SLOTS, STORE_IDS, NOT_INCLUDED } from './quote.js';", "fmtMoney, fmtDate, LINE_LABELS, SLOTS, STORE_IDS, REGIONS, NOT_INCLUDED, setActiveRegion, regionOf } from './quote.js';")
    P.sub(f, "layerOptionFor, SUGGESTED } from './supplier-products.js';", "layerOptionFor, SUGGESTED, brandMatch, BRAND_FOLLOW_KINDS, storeProductId } from './supplier-products.js';")
    P.sub(f, "const MN = 'menards-3064', HD = 'homedepot-4301';\n",
          "const MN = 'menards-3064', HD = 'homedepot-4301';\nconst isHD = (id) => /^homedepot-/.test(id || '');\nconst STORE_LABEL = { 'menards-3064': 'Menards', 'homedepot-4301': 'Home Depot', 'homedepot-3102': 'Missoula', 'homedepot-3106': 'Helena', 'homedepot-3105': 'Kalispell' };\nconst regionForStore = (id) => Object.entries(REGIONS).find(([, v]) => v.includes(id))?.[0] || 'sioux-falls';\n")
    # --- products of the active region only (the catalog object holds both)
    P.sub(f, "  const allProducts = () => catalog?.products || [];", "  const allProducts = () => (catalog?.products || []).filter((p) => !p.store || STORE_IDS.includes(p.store));   // the active region's stores")
    # --- the price lock
    P.sub(f, "  const job = () => S.job;\n", "  const job = () => S.job;\n  const priceLocked = () => !!(ctx.priceLocked && ctx.priceLocked());   // desk estimate: quantities only until it is field-confirmed\n  const crewNow = () => list.crew || priceLocked();\n")
    # --- new job: the active region's first store
    P.sub(f, "      name: 'Untitled roof', shownStore: MN, roofSource: 'store',", "      name: 'Untitled roof', shownStore: STORE_IDS[0], roofSource: 'store',")
    # --- choose(): same item at the other Home Depot stores, and the brand rule (Missoula region only: RLS's Sioux Falls picks stay as they are)
    followbrand = between(ls, "  /**\n   * After a shingle is chosen: at each store", "    return [...changedShown];\n  }\n")
    P.sub(f, """    sel[sp.store] = next;
    let done = Promise.resolve();
    if (sp.store === job().shownStore) done = applySlots([slot]);""", """    sel[sp.store] = next;
    // Missoula region: the other Home Depot stores sell the same item number, so the choice follows when the store is switched
    if (regionOf() === 'missoula') for (const sid of STORE_IDS) {
      if (sid === sp.store || !sp.baseId) continue;
      const twin = findProduct(catalog, storeProductId(sp.baseId, sid));
      if (twin) sel[sid] = { productId: twin.id, color: color ?? null, source: 'chosen' };
    }
    // owner rule (Missoula region): hip and ridge cap and starter follow the shingle's brand
    const followed = slot === 'covering' && regionOf() === 'missoula' ? followBrand(sel) : [];
    let done = Promise.resolve();
    if (sp.store === job().shownStore) done = applySlots([slot, ...followed]);""", why="twin store choice and brand rule")
    P.sub(f, "  /** A toast with one action button (the toast hides itself after a few seconds). */", followbrand + "\n  /** A toast with one action button (the toast hides itself after a few seconds). */")
    # --- Home Depot checks and labels
    P.sub(f, "    const hasHD = sc.some((p) => p.store === HD);", "    const hasHD = sc.some((p) => isHD(p.store));")
    P.sub(f, "    const hasHD = scope().some((p) => p.store === HD);", "    const hasHD = scope().some((p) => isHD(p.store));")
    P.sub(f, "    if (sp.store !== HD || !sp.stock) return null;", "    if (!isHD(sp.store) || !sp.stock) return null;")
    P.sub(f, "const w = segmented([[MN, 'Menards'], [HD, 'Home Depot']], () => job()?.shownStore, (v) => showStore(v), 'Store whose products are on the roof');",
          "const w = segmented(STORE_IDS.map((id) => [id, STORE_LABEL[id]]), () => job()?.shownStore, (v) => showStore(v), 'Store whose products are on the roof');")
    # --- supplier cards of the active region
    P.sub(f, "      if (!catalog && s.id !== 'studio') continue;\n      if (q &&", "      if (!catalog && s.id !== 'studio') continue;\n      if (s.id !== 'studio' && s.id !== 'all' && !STORE_IDS.includes(s.id)) continue;   // the active region's stores only\n      if (q &&")
    P.sub(f, "    return `${s.sub} · ${n} products`;", "    return `${s.id === 'all' && regionOf() === 'missoula' ? 'Compare the three stores' : s.sub} · ${n} products`;")
    # --- opening a saved project of the other region switches the region first
    P.sub(f, "    const next = jobFromProject(p);\n    let cmp = null;", "    const next = jobFromProject(p);\n    setRegion(regionForStore(next.shownStore));\n    let cmp = null;")
    # --- the region switch itself
    P.sub(f, "  /** The shown store's covering as a studio product, for the first draw (null without a catalog). */", r"""  /**
   * Which stores the job is priced from: 'sioux-falls' (RLS's Menards and Home Depot #4301, the default) or 'missoula' (the three Montana Home
   * Depot stores). A measured house names its region in houses/index.json. Choices made for the other region's stores stay in S.job.selections;
   * the stores of the new region get their suggested basket where nothing is chosen. Returns when the shown store's products are on the roof.
   */
  function setRegion(id) {
    const before = regionOf();
    setActiveRegion(id);
    if (!catalog || !S.job || regionOf() === before) return Promise.resolve();
    const fill = suggestedSelections(catalog);
    for (const slot of SLOTS) {
      const bySlot = S.job.selections[slot] || (S.job.selections[slot] = {});
      for (const st of STORE_IDS) if (!bySlot[st]) bySlot[st] = fill[slot][st] ?? null;
    }
    if (!STORE_IDS.includes(S.job.shownStore)) S.job.shownStore = STORE_IDS[0];
    if (nav.supplier && nav.supplier !== 'studio' && nav.supplier !== 'all' && !STORE_IDS.includes(nav.supplier)) Object.assign(nav, { level: 1, supplier: null, project: null, type: null, search: null });
    const oldSwitch = document.querySelector('#sfLCtl .sf-roofsw');   // the List tab's store switch is built once: give it the new region's stores
    if (oldSwitch) oldSwitch.replaceWith(roofSwitch());
    roofSwitches.forEach((w) => w.sync());
    const done = applySlots(SLOTS);
    if ($('matGrid')) renderNav();
    refresh();
    return done;
  }

  /** The shown store's covering as a studio product, for the first draw (null without a catalog). */""", why="region switch")
    P.sub(f, "      showStore: (storeId) => { ensure(); return showStore(storeId); },", "      showStore: (storeId) => { ensure(); return showStore(storeId); },\n      region: (r) => { ensure(); return r ? setRegion(r) : regionOf(); },")


PATCH_STEPS.append(patch_supplier_ui)


# ---------------------------------------------------------------------------
# js: app.js. Measure tiers (js/measure.js), the per-region catalog, the house body, the Renders link and gzip-packed models.

def patch_app(P, lab):
    f = "js/app.js"
    la = read(os.path.join(lab, "js", "app.js"))
    # imports
    P.sub(f, "import { createSolar } from './solar.js';", "import { createSolar } from './solar.js';\nimport { createMeasureUI } from './measure.js';\nimport { mergeCatalogs } from './supplier-products.js';\nimport { resolveHouseId } from './legacy-names.js';")
    P.sub(f, "async function openMeasuredHouse(id, { instant = false } = {}) {\n  const h = S.measuredHouses.find((x) => x.id === id);", "async function openMeasuredHouse(id, { instant = false } = {}) {\n  id = resolveHouseId(id);   // ?measured=<old id> and saved projects keep working\n  const h = S.measuredHouses.find((x) => x.id === id);", why="old house id still opens the house")
    # a page whose security policy has no 'wasm-unsafe-eval' refuses the meshopt decoder's WebAssembly: keep that refusal quiet (the lab does the same)
    P.sub(f, "\nconst S = {", "\n// The meshopt decoder compiles WebAssembly as soon as it is imported; the artifact's policy refuses that. Only meshopt-compressed models need it.\nMeshoptDecoder.ready?.catch?.(() => {});\n\nconst S = {", why="quiet meshopt refusal")
    # the catalog: RLS's Sioux Falls file and the Missoula file as one object (stores of both regions; a job uses its region's stores)
    P.sub(f, "  supplierPromise ??= fetch('catalog/suppliers/sioux-falls.json').then((r) => (r.ok ? r.json() : null)).catch(() => null);",
          "  const get = (u) => fetch(u).then((r) => (r.ok ? r.json() : null)).catch(() => null);\n"
          "  supplierPromise ??= Promise.all([get('catalog/suppliers/sioux-falls.json'), get('catalog/suppliers/missoula-products.json')]).then(([sf, mt]) => mergeCatalogs(sf, mt));")
    P.sub(f, "/** The Sioux Falls store catalog (lab project sioux-falls-studio), loaded once on first use. Null when missing. */",
          "/** The store catalog, loaded once on first use: Sioux Falls (RLS's own) merged with the Missoula Home Depot file. Null when missing. */")
    # measure hooks in the stores ctx and the project state
    P.sub(f, "  glbName: () => S.glb?.fileName ?? null,\n", "  glbName: () => S.glb?.fileName ?? null,\n"
          "  priceLocked: () => measureUI.priceLocked(),\n"
          "  lineLabel: (slot) => measureUI.lineLabel(slot), lineWarnings: (slot) => measureUI.lineWarnings(slot), lowSlope: () => measureUI.lowSlope(), extraLines: () => measureUI.extraLines(), unmeasured: () => measureUI.unmeasured(),\n")
    P.sub(f, "    layers: { options: { ...layers.options }, custom: layers.custom.map(({ texSet, ...c }) => c), hidden: [...layers.layers.values()].filter((r) => !r.userVisible).map((r) => r.id) },\n  }),",
          "    layers: { options: { ...layers.options }, custom: layers.custom.map(({ texSet, ...c }) => c), hidden: [...layers.layers.values()].filter((r) => !r.userVisible).map((r) => r.id) },\n    measure: measureUI.save(),\n  }),")
    P.sub(f, "// Rooftop solar designer (Materials > Solar): panels on the roof planes, dragged and grown in 3D.",
          "// Missoula measurement tiers: the tier label, the field-confirm form and the price lock (measure.js owns S.measure).\n"
          "const measureUI = createMeasureUI({\n  S, toast, selectTab, onChange: () => { renderTakeoff(); updateChips(); },\n"
          "  loadModel: (url, opts) => loadHouseModel(url, { body: S.measuredHouses.find((x) => x.id === S.measure?.id)?.body || null, ...opts }),\n});\n\n"
          "// Rooftop solar designer (Materials > Solar): panels on the roof planes, dragged and grown in 3D.")
    P.sub(f, "  await stores.applyJob(p, { fresh });\n", "  await stores.applyJob(p, { fresh });\n  if (p.measure) await measureUI.load(p.measure);\n")
    P.sub(f, "  $('chipSquares').textContent = `${layers.measure.squares.toFixed(1)} sq`;\n", "  $('chipSquares').textContent = `${layers.measure.squares.toFixed(1)} sq`;\n  measureUI.render();\n")
    P.sub(f, "S.presetId = e.target.value; S.glb = null; buildHouse(); frameView(false);",
          "S.presetId = e.target.value; S.glb = null; measureUI.close(); stores.api.region('sioux-falls'); buildHouse(); frameView(false);")
    P.sub(f, "  loadHouse: (url) => loadHouseModel(url),\n", "  loadHouse: (url) => loadHouseModel(url),\n"
          + between(la, "  measure: { state: () => measureUI.state()", "status: (q) => measureUI.quantityStatus(q) },\n"))
    # projects: Renders link, region, body, measure open/close
    P.sub(f, """<div class="row"><button class="btn primary" type="button">Open project</button><a class="btn" target="_blank" rel="noopener">Report</a></div>`;""",
          """<div class="row"><button class="btn primary" type="button">Open project</button><a class="btn" data-link="report" target="_blank" rel="noopener">Report</a><a class="btn" data-link="renders" target="_blank" rel="noopener">Renders</a></div>`;""")
    P.sub(f, """    const a = card.querySelector('a');
    if (h.report) a.href = h.report; else a.remove();
""", """    const a = card.querySelector('a[data-link="report"]'), r = card.querySelector('a[data-link="renders"]');
    if (h.report) a.href = h.report; else a.remove();
    if (h.report && h.media) r.href = `${h.report}#s-renders`; else r.remove(); // renders are shown in the project's report (media.json lists the slots)
""")
    P.sub(f, "  await loadHouseModel(h.glb, { verified: detail.verified || h.verified || null, label: h.label });\n",
          "  await stores.api.region(h.region || 'sioux-falls');   // the stores this job is priced from\n"
          "  await loadHouseModel(h.glb, { verified: detail.verified || h.verified || null, label: h.label, body: h.body || null });\n"
          "  if (h.measure) await measureUI.open(h, detail.verified || h.verified || null); else measureUI.close();\n")
    # the house body next to the roof (a separate glTF in the roof's frame)
    P.sub(f, """    const root = gltf.scene;
    const unit = Number($('pUnits').value) || 1;
    root.scale.setScalar(unit);
    root.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(root);
    root.position.x -= (box.min.x + box.max.x) / 2;
    root.position.z -= (box.min.z + box.max.z) / 2;
    root.position.y -= box.min.y;
    root.updateMatrixWorld(true);
    root.traverse((o) => { if (o.isMesh) { o.castShadow = o.receiveShadow = true; } });
    const { planes, roofTris } = extractRoofPlanes(root);""", """    const root = gltf.scene;
    // House body (walls, openings, deck) of a measured job: a separate glTF in the roof's own frame. It joins the roof for
    // placement (so the walls stand on the ground) and is added back after the roof planes are found, so it is never roof.
    let bodyScene = null;
    if (opts.body) {
      try { bodyScene = (await loader.parseAsync(await embeddedGltfToGlb(opts.body), '')).scene; bodyScene.name = 'HouseBody'; }
      catch (e) { toast(`The house body could not be loaded (${e.message || e}); showing the roof alone.`); }
    }
    const unit = Number($('pUnits').value) || 1;
    root.scale.setScalar(unit);
    if (bodyScene) root.add(bodyScene);
    root.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(root);
    root.position.x -= (box.min.x + box.max.x) / 2;
    root.position.z -= (box.min.z + box.max.z) / 2;
    root.position.y -= box.min.y;
    if (bodyScene) root.remove(bodyScene);
    root.updateMatrixWorld(true);
    root.traverse((o) => { if (o.isMesh) { o.castShadow = o.receiveShadow = true; } });
    const { planes, roofTris } = extractRoofPlanes(root);
    if (bodyScene) { bodyScene.traverse((o) => { if (o.isMesh) { o.castShadow = o.receiveShadow = true; } }); root.add(bodyScene); root.updateMatrixWorld(true); }
    // the roof model's plain `Walls` box would hide the body's siding, openings and trim, so the body replaces it
    if (bodyScene) root.traverse((o) => { if (o.isMesh && o.name === 'Walls' && !bodyScene.getObjectById(o.id)) o.visible = false; });""")
    # the saved view can be framed at another aspect (render_drone.js makes the project thumbnail with it)
    P.sub(f, "function frameHouseView(view, instant = false) {", "function frameHouseView(view, instant = false, aspect = camera.aspect) {")
    P.sub(f, "const dist = Math.max(r / tanV, r / (tanV * Math.max(0.2, camera.aspect))) * fit;\n  center.y = box.min.y + size.y * 0.42;", "const dist = Math.max(r / tanV, r / (tanV * Math.max(0.2, aspect))) * fit;\n  center.y = box.min.y + size.y * 0.42;")
    P.sub(f, "  three: { THREE, scene, camera, renderer, controls },\n", "  three: { THREE, scene, camera, renderer, controls },\n  /** Frame the open house from its saved view at a given aspect ratio (scripts/render_drone.js makes the project thumbnail with it). */\n  frameHouse: (aspect, fit) => { if (S.houseView) frameHouseView(fit ? { ...S.houseView, fit } : S.houseView, true, aspect); },\n")
    P.sub(f, "S.glb = { swaps, fileName: typeof fileOrUrl === 'string' ? fileOrUrl.split('/').pop() : fileOrUrl.name, verified: opts.verified || null };",
          "S.glb = { swaps, fileName: typeof fileOrUrl === 'string' ? fileOrUrl.split('/').pop() : fileOrUrl.name, verified: opts.verified || null, body: bodyScene ? opts.body : null };")
    # gzip-packed embedded models (the body, and any model that shrink_site.py packed): the native DecompressionStream, no wasm
    P.sub(f, """  const m = /^data:[^,]*;base64,(.*)$/s.exec(bufs[0].uri || '');
  if (!m) throw new Error('Embedded model buffer is not a base64 data URL.');
  const bin = Uint8Array.from(atob(m[1]), (c) => c.charCodeAt(0));""", """  const m = /^data:([^,;]*);base64,(.*)$/s.exec(bufs[0].uri || '');
  if (!m) throw new Error('Embedded model buffer is not a base64 data URL.');
  let bin = Uint8Array.from(atob(m[2]), (c) => c.charCodeAt(0));
  if (m[1] === 'application/gzip') { // gzip-packed buffer (about 4x smaller); DecompressionStream is native, no wasm
    if (typeof DecompressionStream === 'undefined') throw new Error('This browser cannot unzip the house model (DecompressionStream).');
    bin = new Uint8Array(await new Response(new Blob([bin]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer());
  }""")


PATCH_STEPS.append(patch_app)


if __name__ == "__main__":
    sys.exit(main())
