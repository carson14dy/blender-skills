#!/usr/bin/env python3 -I
"""Build products.json, <company>.json, mapping.json from parsed/*.json (no network).
Every product: price null + priceNote 'Quote: price from the branch'. Run: python3 -I scripts/build.py"""
import json, os, re, html, collections, urllib.parse
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..')
P = lambda *a: os.path.join(ROOT, *a)
J = lambda f: json.load(open(P(f)))
NOTE = 'Quote: price from the branch'
SUP = {s['slug']: s for s in json.load(open(os.path.join(ROOT, '../../suppliers-mt/suppliers.json')))['suppliers']}
GROUPS = {
    'abc': ['abc-supply-missoula', 'abc-supply-kalispell'],
    'srs': ['srs-building-products-missoula'],
    'macarthur': ['macarthur-co-missoula'],
    'bfs': ['builders-firstsource-missoula', 'bfs-butte', 'bfs-east-helena', 'bfs-kalispell'],
    'convoy': ['convoy-supply-helena'],
    'nw-drywall': ['nw-drywall-roofing-helena', 'nw-drywall-roofing-kalispell'],
    'macon': ['macon-supply-missoula', 'macon-supply-helena', 'macon-supply-kalispell'],
}
# ---- studio kinds that exist today (materials-taxonomy.js) and proposed new ones
EXISTING = {'architectural', 'threeTab', 'panel', 'proRib', 'corrugated', 'standingSeam', 'proSnap', 'stoneCoated', 'cedar', 'undercourse',
            'shingleCap', 'metalCap', 'starter', 'dripEdge', 'rakeTrim', 'valley', 'ridgeVent', 'closure', 'synthetic', 'felt', 'baseSheet', 'iceWater', 'flashingTape', 'gutterApron'}
# proposed kind -> (target studio type id, existing type or NEW type proposal, label, layer, why)
PROPOSED = {
    'asphaltShingle': ('architectural', False, 'Asphalt shingle (style not stated)', 'covering', 'Site says "asphalt shingles, architectural or 3-tab" without splitting them; show under Architectural until a line is known.'),
    'metalRoofing': ('metalRoofing', True, 'Metal roofing (profile not stated)', 'covering', 'Distributor lists metal roofing by manufacturer only (steel panel, standing seam, stamped shingle all mixed).'),
    'compositeShingle': ('compositeRoofing', True, 'Composite / synthetic shingle or shake', 'covering', 'Brava, DaVinci, EcoStar, CertainTeed Symphony style polymer shake and slate; no studio type yet.'),
    'roofTile': ('tileSlate', False, 'Clay / concrete roof tile', 'covering', 'Fits the empty Tile and slate type.'),
    'slateRoof': ('tileSlate', False, 'Natural slate', 'covering', 'Fits the empty Tile and slate type.'),
    'rollRoofing': ('rollRoofing', False, 'Roll roofing', 'covering', 'Fits the empty Roll roofing type.'),
    'lowSlopeMembrane': ('lowSlope', True, 'Low-slope membrane (TPO/EPDM/PVC/mod-bit/BUR)', 'covering', 'Commercial / flat-roof systems; not residential steep-slope but listed by every distributor.'),
    'stepFlashing': ('flashing', False, 'Step / wall flashing', 'flashing', 'Fits the empty Roof flashing type.'),
    'pipeFlashing': ('flashing', False, 'Pipe flashing / boot', 'flashing', 'Fits the empty Roof flashing type.'),
    'flashing': ('flashing', False, 'Other roof flashing (chimney, dormer, kickout, trim coil)', 'flashing', 'Fits the empty Roof flashing type.'),
    'roofVent': ('roofVents', False, 'Roof vent (box, turbine, power, plumbing, soffit/eave)', 'roofVent', 'Fits the empty Roof vents type; ridge vents stay in the existing ridgeVent kind.'),
    'roofingNail': ('nails', False, 'Roofing nail / staple', 'fastener', 'Fits the empty Roof nails type.'),
    'fastener': ('nails', False, 'Other roofing fastener / plate', 'fastener', 'Fits Roof nails (generic fasteners).'),
    'sealant': ('sealants', False, 'Roof cement, sealant, caulk or coating', 'sealant', 'Fits the empty Sealants and coatings type.'),
    'skylight': ('skylights', True, 'Skylight / roof hatch', 'skylight', 'No studio type for skylights.'),
    'gutter': ('gutterSystems', False, 'Gutter / downspout system', 'gutter', 'Fits the empty Gutters and downspouts type.'),
    'soffitFascia': ('soffitFascia', True, 'Soffit, fascia and trim', 'soffit', 'No studio type for soffit / fascia / roof-edge trim.'),
    'roofInsulation': ('roofInsulation', True, 'Roof insulation / cover board', 'insulation', 'No studio type for roof insulation.'),
    'slipSheet': ('felt', False, 'Slip sheet / rosin paper', 'underlayment', 'Goes with Felt and base sheet.'),
    'tileAccessory': ('tileSlate', False, 'Tile / slate accessory', 'covering', 'Accessories sold with the tile line.'),
    'underlaymentOther': ('synthetic', False, 'Underlayment (type not stated)', 'underlayment', 'Underlayment listed without felt/synthetic split.'),
    'drain': ('lowSlope', True, 'Roof drain / scupper', 'other', 'Low-slope accessories.'),
    'unsorted': ('other', False, 'Roofing product (kind not stated)', 'other', 'Line or product type not stated by the distributor.'),
}
NEW_TYPES = {
    'metalRoofing': ('roof', 'Metal roofing (profile not stated)'),
    'compositeRoofing': ('roof', 'Composite shingles and shakes'),
    'lowSlope': ('roof', 'Low-slope membranes and accessories'),
    'skylights': ('accessories', 'Skylights and roof hatches'),
    'soffitFascia': ('accessories', 'Soffit, fascia and roof-edge trim'),
    'roofInsulation': ('accessories', 'Roof insulation'),
}
LAYER = {k: v[3] for k, v in PROPOSED.items()}
LAYER.update({'architectural': 'covering', 'threeTab': 'covering', 'panel': 'covering', 'proRib': 'covering', 'corrugated': 'covering', 'standingSeam': 'covering', 'proSnap': 'covering',
              'stoneCoated': 'covering', 'cedar': 'covering', 'shingleCap': 'ridgeCap', 'metalCap': 'ridgeCap', 'starter': 'starter', 'dripEdge': 'dripEdge', 'rakeTrim': 'dripEdge',
              'valley': 'valley', 'ridgeVent': 'ridgeVent', 'synthetic': 'underlayment', 'felt': 'underlayment', 'baseSheet': 'underlayment', 'iceWater': 'iceWater', 'closure': 'ridgeVent',
              'flashingTape': 'underlayment', 'gutterApron': 'dripEdge', 'undercourse': 'covering'})

products = []; seen_ids = collections.Counter()
def slugify(s): return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')[:70]
def add(group, kind, name, brand, source, fetched, carried, basis, url, line=None, colors=None, gran='category', extra=None, sku=None):
    assert kind in EXISTING or kind in PROPOSED, kind
    pid = f"{group}-{slugify(sku or (brand or '') + '-' + name)}"
    seen_ids[pid] += 1
    if seen_ids[pid] > 1: pid += f"-{seen_ids[pid]}"
    p = {'id': pid, 'layer': LAYER[kind], 'kind': kind, 'name': name, 'brand': brand, 'line': line, 'colors': [{'name': c} for c in (colors or [])],
         'granularity': gran, 'source': source, 'sourceUrl': url, 'fetched_at': fetched, 'carriedBy': carried, 'carryBasis': basis,
         'prices': {s: {'price': None, 'priceNote': NOTE, 'url': url, 'fetched_at': fetched} for s in carried}}
    if sku: p['sku'] = sku
    if extra: p.update(extra)
    products.append(p); return p

# ---------------------------------------------------------------- ABC
ABC_KIND = {
    'steep-slope-roofing/asphalt-shingles': 'asphaltShingle', 'steep-slope-roofing/metal-roofing': 'metalRoofing', 'steep-slope-roofing/composite-shingles': 'compositeShingle',
    'steep-slope-roofing/cedar-shakes-shingles': 'cedar', 'steep-slope-roofing/concrete-clay-roof-tiles': 'roofTile', 'steep-slope-roofing/slate-roof-tiles': 'slateRoof',
    'roofing-accessories/underlayment': 'underlaymentOther', 'roofing-accessories/ice-water-shield': 'iceWater', 'roofing-accessories/vents': 'roofVent',
    'roofing-accessories/fasteners': 'fastener', 'roofing-accessories/cements-coatings': 'sealant', 'roofing-accessories/metal-roofing-accessories': 'flashing',
    'rain-gutters-guards-downspouts/aluminum-rain-gutters-guards-downspouts': 'gutter', 'rain-gutters-guards-downspouts/copper-rain-gutters-guards-downspouts': 'gutter',
    'rain-gutters-guards-downspouts/steel-rain-gutters-guards-downspouts': 'gutter', 'windows-doors/skylights': 'skylight', 'roofing-insulation': 'roofInsulation',
    'siding/siding-trims-accessories': 'soffitFascia'}
ABC_LABEL = {'underlaymentOther': 'underlayment', 'flashing': 'metal roofing accessories (flashing, trim, drip edge)', 'sealant': 'roof cement and coatings', 'fastener': 'roofing fasteners',
             'soffitFascia': 'siding trims and accessories (soffit/fascia/trim)', 'roofInsulation': 'roofing insulation'}
def clean_brand(b): return html.unescape(b).replace('&#038;', '&').strip()
abc = J('parsed/abc.json'); n_abc = 0
for url, v in abc.items():
    key = url.split('/products/')[1].rstrip('/')
    kind = ABC_KIND.get(key)
    if not kind: continue
    label = ABC_LABEL.get(kind) or v['category'].lower().replace('&#038;', '&')
    for b in v['brands']:
        b = clean_brand(b)
        nm = f"{b} {label}" if kind not in ('gutter',) else f"{b} {html.unescape(v['category']).lower()}"
        add('abc', kind, nm.replace('&#038;', '&'), b, 'company catalogue', v['fetched_at'], GROUPS['abc'], 'company catalogue, branch stock not stated ("not available at all locations"; ABC Location Finder shows branch brands but is script-rendered, not captured)', url, gran='brand')
        n_abc += 1

# ---------------------------------------------------------------- Convoy
conv = J('parsed/convoy.json')
SITE_BRAND = {'bpcan.com': 'BP (Building Products of Canada)', 'certainteed.com': 'CertainTeed', 'gaf.ca': 'GAF', 'gaf.com': 'GAF', 'malarkeyroofing.com': 'Malarkey', 'pabcoroofing.com': 'PABCO',
              'decra.com': 'DECRA', 'edcoproducts.com': 'EDCO', 'nuraymetals.com': 'Nu-Ray Metals', 'vicwest.com': 'Vicwest', 'westform.com': 'Westform Metals', 'westmansteel.com': 'Westman Steel',
              'watkinsawmills.com': 'Watkins Sawmills', 'boralroof.com': 'Boral', 'davinciroofscapes.com': 'DaVinci Roofscapes', 'ecostarllc.com': 'EcoStar', 'ludowici.com': 'Ludowici',
              'flashco.com': 'FlashCo', 'metalera.com': 'Metal-Era', 'acudor.com': 'Acudor', 'bilco.com': 'Bilco', 'columbiaskylights.com': 'Columbia Skylights', 'crystaliteinc.com': 'CrystaLite',
              'dayliter.com': 'Dayliter', 'maxammetal.com': 'Maxam Metal', 'velux.ca': 'VELUX', 'babcockdavis.com': 'Babcock-Davis', 'soprema.ca': 'Soprema', 'soprema.us': 'Soprema',
              'atlanticcoatedpapers.com': 'Atlantic Coated Papers', 'epilay.com': 'Epilay', 'ftsyn.com': 'FT Synthetics', 'halind.com': 'HAL Industries', 'interwrap.com': 'Interwrap', 'roofnado.ca': 'Roofnado',
              'omgroofing.com': 'OMG Roofing Products', 'sfsintecusa.com': 'SFS Intec', 'trufast.com': 'TRUFAST', 'basf.com': 'BASF', 'chemlink.com': 'Chem Link', 'gaco.com': 'Gaco', 'henkel.com': 'Henkel',
              'karnakcorp.com': 'Karnak', 'ppgpaints.com': 'PPG', 'tremcosealants.com': 'Tremco Sealants', 'airvent.com': 'Air Vent', 'canadagogreen.com': 'Canada Go Green', 'canplas.com': 'Canplas',
              'cor-a-vent.com': 'Cor-A-Vent', 'famcomfg.com': 'Famco', 'greaseguard.com': 'Grease Guard', 'lomanco.com': 'Lomanco', 'menzies-metal.com': 'Menzies Metal', 'norwesco.com': 'Norwesco',
              'oatey.com': 'Oatey', 'ohagin.com': "O'Hagin", 'ventilation-maximum.com': 'Ventilation Maximum', 'balcousa.com': 'Balco', 'polyglass.us': 'Polyglass', 'tremcoroofing.com': 'Tremco Roofing',
              'carlislesyntec.com': 'Carlisle SynTec', 'duro-last.com': 'Duro-Last', 'holcimelevate.com': 'Holcim Elevate', 'bitumar.com': 'Bitumar', 'usg.com': 'USG', 'gp.com': 'Georgia-Pacific',
              'mslfibre.com': 'MSL', 'unitedasphalt.com': 'United Asphalt', 'inlandcoatings.com': 'Inland Coatings', 'carlisleccw.com': 'Carlisle CCW', 'dmxmembranes.com': 'DMX Plastics',
              'thalermetal.com': 'Thaler Metal', 'platinumtechnologies.com': 'Platinum Technologies', 'cantech.com': 'Cantech', 'fabrene.com': 'Fabrene', 'layfieldgroup.com': 'Layfield', 'mercplastics.com': 'Merc Plastics'}
CONV_KIND = {'Asphalt Shingles': ('asphaltShingle', 'asphalt shingles'), 'Metal Roofing': ('metalRoofing', 'metal roofing'), 'Cedar Shakes & Shingles': ('cedar', 'cedar shakes and shingles'),
             'Composite Roofing': ('compositeShingle', 'composite roofing'), 'Flashings': ('flashing', 'flashings'), 'Skylights & Roof Hatches': ('skylight', 'skylights and roof hatches'),
             'Underlayment': ('underlaymentOther', 'underlayment'), 'Drains': ('drain', 'roof drains'), 'Fasteners': ('fastener', 'roofing fasteners'),
             'Caulking & Adhesives': ('sealant', 'caulking and adhesives'), 'Ventilation': ('roofVent', 'ventilation'), 'SBS Modified': ('lowSlopeMembrane', 'SBS modified bitumen'),
             'Single-Ply': ('lowSlopeMembrane', 'single-ply membrane'), 'Built Up Roofing': ('lowSlopeMembrane', 'built-up roofing')}
for url, v in conv.items():
    for cat, ents in v['categories'].items():
        if cat not in CONV_KIND: continue
        kind, label = CONV_KIND[cat]; seen = set()
        for e in ents:
            b = SITE_BRAND.get(e['site']) or e['site']
            if (b, kind) in seen: continue
            seen.add((b, kind))
            add('convoy', kind, f'{b} {label}', b, 'company catalogue', v['fetched_at'], GROUPS['convoy'],
                'company catalogue, branch stock not stated ("some manufacturers may not be available at all locations"); site is shared with Convoy Canada, brand logos link to .ca sites for some', url, gran='brand')

# ---------------------------------------------------------------- NW Drywall
nw = J('parsed/nw-drywall.json')
NW_MAP = {  # (section, entry name) -> (kind, brand, line)
    ('Metal Roofing', 'Metal Sales'): ('metalRoofing', 'Metal Sales Manufacturing', None),
    ('Metal Roofing', 'Tamko Metal Works'): ('metalRoofing', 'TAMKO', 'MetalWorks (Aston Wood steel shingle linked)'),
    ('Metal Roofing', 'CertainTeed Presidio'): ('metalRoofing', 'CertainTeed', 'Presidio'),
    ('Specialty Roofing', 'Boral'): ('compositeShingle', 'Boral', None), ('Specialty Roofing', 'DaVinci'): ('compositeShingle', 'DaVinci Roofscapes', None),
    ('Specialty Roofing', 'Decra'): ('stoneCoated', 'DECRA', None), ('Specialty Roofing', 'Symphony'): ('compositeShingle', 'CertainTeed', 'Symphony'),
    ('Cedar Shakes and Shingles', 'Benjamin Obdyke'): ('cedar', 'Benjamin Obdyke', None), ('Cedar Shakes and Shingles', 'S & W Forrest Products'): ('cedar', 'S&W Forest Products', None),
    ('Asphalt Shingles', 'CertainTeed'): ('asphaltShingle', 'CertainTeed', None), ('Asphalt Shingles', 'GAF'): ('asphaltShingle', 'GAF', None), ('Asphalt Shingles', 'Tamko'): ('asphaltShingle', 'TAMKO', None),
    ('Asphalt Shingles', 'Malarkey'): ('asphaltShingle', 'Malarkey', None), ('Asphalt Shingles', 'Owens Corning'): ('architectural', 'Owens Corning', 'Duration series (link target)'),
    ('Commercial, Low Slope Roofing', 'Flintastic'): ('lowSlopeMembrane', 'CertainTeed', 'Flintastic (self-adhered)'), ('Commercial, Low Slope Roofing', 'Genflex'): ('lowSlopeMembrane', 'Genflex', None),
    ('Commercial, Low Slope Roofing', 'DensDeck'): ('roofInsulation', 'Georgia-Pacific', 'DensDeck roof board'),
    ('Underlayments, Vents and Flashing', 'Interwrap'): ('synthetic', 'Interwrap', None), ('Underlayments, Vents and Flashing', 'Gorilla Guard'): ('felt', 'Atlas Roofing', 'Gorilla Guard EverFelt 30 (link target)'),
    ('Underlayments, Vents and Flashing', 'Lion Guard (Carlisle)'): ('iceWater', 'Carlisle', 'Lion Guard ice and water'), ('Underlayments, Vents and Flashing', 'Air Vent'): ('roofVent', 'Air Vent', None),
    ('Underlayments, Vents and Flashing', 'Quarrix'): ('roofVent', 'Quarrix', None), ('Underlayments, Vents and Flashing', 'Duraflo'): ('roofVent', 'Duraflo', None),
    ('Underlayments, Vents and Flashing', 'Lomanco'): ('roofVent', 'Lomanco', None), ('Underlayments, Vents and Flashing', 'Klauer'): ('soffitFascia', 'Klauer', 'soffit (link target)')}
for sec, ents in nw['sections'].items():
    for e in ents:
        m = NW_MAP.get((sec, e['name']))
        if not m: continue
        kind, brand, line = m
        nm = f"{brand} {line}" if line else f"{brand} ({sec.lower()})"
        add('nw-drywall', kind, nm, brand, 'company catalogue (product page lists all four stores)', nw['fetched_at'], GROUPS['nw-drywall'],
            'company product page for Belgrade, Great Falls, Helena and Kalispell; ' + (e['note'] + '; ' if e['note'] else '') + 'branch stock not stated', nw['url'], line=line,
            gran='line' if line else 'brand', extra={'sectionOnSite': sec, 'manufacturerLink': e['link']})

# ---------------------------------------------------------------- BFS
bfs = J('parsed/bfs.json')
BFS_ITEMS = [('ASPHALT', 'asphaltShingle', 'Asphalt shingles (brands not named)'), ('METAL', 'metalRoofing', 'Metal roofing panels and shingles (brands not named)'),
             ('VENTILATION', 'roofVent', 'Roof ventilation: gable, soffit and ridge vents (brands not named)'), ('UNDERLAYMENTS', 'felt', 'Felt underlayment (brands not named)'),
             ('UNDERLAYMENTS', 'iceWater', 'Ice and water underlayment (brands not named)'), ('UNDERLAYMENTS', 'synthetic', 'Synthetic underlayment (brands not named)'),
             ('FLASHING/TRIM', 'dripEdge', 'Drip caps and drip edge (brands not named)'), ('FLASHING/TRIM', 'flashing', 'Roof flashing and roof canals (brands not named)')]
for sec, kind, nm in BFS_ITEMS:
    add('bfs', kind, nm, None, 'company catalogue', bfs['fetched_at'], GROUPS['bfs'],
        'company roofing page: "Products vary by location. Please contact your local store for availability."; the three Montana branch pages (Butte, East Helena, Kalispell) list lumber, doors, windows, trusses etc. and do NOT list roofing; Missoula has no branch page',
        bfs['url'], gran='category', extra={'sectionOnSite': sec, 'branchPagesListRoofing': False})

# ---------------------------------------------------------------- MaCon
mc = J('parsed/macon.json')
MC_MAN = {'atlasroofing.com': ('Atlas Roofing', 'underlaymentOther', 'Atlas Roofing (underlayment/shingles)'), 'decra.com': ('DECRA', 'stoneCoated', None),
          'davinciroofscapes.com': ('DaVinci Roofscapes', 'compositeShingle', None), 'fabral.com': ('Fabral', 'metalRoofing', None), 'gaf.com': ('GAF', 'asphaltShingle', None),
          'genflex.com': ('Genflex', 'lowSlopeMembrane', None), 'malarkeyroofing.com': ('Malarkey', 'asphaltShingle', None), 'mulehide.com': ('Mule-Hide', 'lowSlopeMembrane', None),
          'duro-last.com': ('Duro-Last', 'lowSlopeMembrane', None), 'flexroofingsystems.com': ('Flex Roofing Systems', 'lowSlopeMembrane', None), 'omgroofing.com': ('OMG Roofing Products', 'fastener', None),
          'skylinesky-lites.com': ('Skyline Sky-Lites', 'skylight', None), 'tremcosealants.com': ('Tremco Sealants', 'sealant', None), 'karnakcorp.com': ('Karnak', 'sealant', None),
          'henry.com': ('Henry', 'sealant', None), 'gaco.com': ('Gaco', 'sealant', None), 'buildgp.com': ('Georgia-Pacific (DensDeck)', 'roofInsulation', None), 'iko.com': ('IKO', 'asphaltShingle', None),
          'geocelusa.com': ('Geocel', 'sealant', None)}
mc_cats = [('METAL ROOFING', 'metalRoofing', 'Metal roofing'), ('SHINGLES', 'unsorted', 'Shingles (commercial roofing category; brand not tied)'), ('SINGLE-PLY ROOFING', 'lowSlopeMembrane', 'Single-ply roofing'),
           ('SKYLIGHTS', 'skylight', 'Skylights'), ('ROOF COATINGS', 'sealant', 'Roof coatings'), ('SHEET METAL', 'flashing', 'Sheet metal'), ('ROOFING FASTENERS', 'fastener', 'Roofing fasteners'),
           ('ROOF DRAINS', 'drain', 'Roof drains'), ('ROOF HATCHES', 'skylight', 'Roof hatches'), ('POLYISO RIGID INSULATION', 'roofInsulation', 'Polyiso rigid insulation'),
           ('GYPSUM ROOFING PRODUCTS', 'roofInsulation', 'Gypsum roofing products (cover board)')]
for cat, kind, label in mc_cats:
    if cat in mc['commercialRoofing']:
        add('macon', kind, label + ' (company category)', None, 'company catalogue', mc['fetched_at'], GROUPS['macon'],
            'company Products page, "Commercial Roofing" group; branch pages (Missoula, Helena, Kalispell) mention concrete products only; a commercial / low-slope side line, not residential shingles', mc['products_url'],
            gran='category', extra={'sectionOnSite': 'Commercial Roofing > ' + cat})
for site, (brand, kind, nm) in MC_MAN.items():
    if site in mc['manufacturers']:
        add('macon', kind, f'{brand} (authorised-distributor list)', brand, 'company catalogue', mc['manufacturers_fetched_at'], GROUPS['macon'],
            'company Manufacturers page ("authorised distributor for"); product type per brand is editorial (what the manufacturer is known for), branch stock not stated', mc['manufacturers_url'], gran='brand',
            extra={'kindBasis': 'editorial, from the manufacturer\'s main product range'})

# ---------------------------------------------------------------- SRS
srs = J('parsed/srs.json')
SRS_BRAND = {  # steep-slope brands -> kind (editorial, manufacturer's main roofing product)
    'GAF': 'asphaltShingle', 'CertainTeed': 'asphaltShingle', 'Atlas Roofing': 'asphaltShingle', 'Malarkey Roofing Products': 'asphaltShingle', 'Owens Corning': 'asphaltShingle', 'Tamko': 'asphaltShingle',
    'Tamco': 'asphaltShingle', 'Johns Manville': 'asphaltShingle', 'Mid-States Asphalt': 'asphaltShingle', 'Tarco': 'asphaltShingle', 'Gap Roofing': 'underlaymentOther', 'Contenental Materials': 'underlaymentOther',
    'Decra': 'stoneCoated', 'Davinci Roofscapes, Inc.': 'compositeShingle', 'Eagle Roofing': 'roofTile', 'McElroy Metal': 'metalRoofing', 'Metal Sales Manufacturing Corp': 'metalRoofing', 'Nu-Ray Metals': 'metalRoofing',
    'Union Corrugating Co': 'metalRoofing', 'Millenium Metals, Inc.': 'metalRoofing', 'Champion Metal': 'flashing', 'Caliber Metals': 'flashing', 'East Coast Metals': 'flashing', 'Jet Metals, LLC': 'flashing',
    'Taylor Metal Products': 'flashing', 'Arts Sheet Metal': 'flashing', 'Flashco': 'flashing', 'Flamco': 'flashing', 'Best Quality Cedar Products, LTD': 'cedar', 'Capital Forest Products': 'cedar',
    'Wolf Creek Cedar': 'cedar', 'SW Forest Products': 'cedar', 'Nutmeg Forest Products': 'cedar', 'Bilco': 'skylight', 'Broan-Nutone': 'roofVent', 'Cosella-Dorken Products, Inc.': 'underlaymentOther',
    'Gaco Western': 'sealant', 'Englert Inc.': 'metalRoofing'}
SRS_ACC = {  # accessories brands that are clearly one product type
    'Air Vent, Inc.': 'roofVent', 'Attic Breeze': 'roofVent', 'Cor-A-Vent': 'roofVent', 'Lomanco Vents': 'roofVent', "O'Hagin": 'roofVent', 'Quarrix Building Products': 'roofVent', 'Ross Manufacturing': 'roofVent',
    'Ventamatic, Ltd': 'roofVent', 'Flashco': 'flashing', 'Flamco': 'flashing', 'Berger Building Products': 'flashing', 'Quality Aluminum': 'flashing', 'Quality Edge': 'soffitFascia', 'Karnak Corporation': 'sealant',
    'Henry': 'sealant', 'APOC': 'sealant', 'Gardner Gibson': 'sealant', 'Tropical Roofing Products': 'sealant', 'Trufast': 'fastener', 'National Nail Corp': 'roofingNail', 'Epilay': 'synthetic',
    'Cosella-Dorken Products, Inc.': 'underlaymentOther', 'Babcock-Davis': 'skylight', 'CrystaLite': 'skylight', 'TAM Skylights': 'skylight', 'Skyline, LLC': 'skylight', 'Bilco': 'skylight',
    'Polyglass': 'iceWater', 'Versico': 'lowSlopeMembrane', 'WeatherBond': 'lowSlopeMembrane', 'Carlisle Syntec': 'lowSlopeMembrane', 'Insulfoam': 'roofInsulation', 'Kingspan Insulation, LLC': 'roofInsulation'}
SRS_BRANCH_CATS = ['Asphalt Shingles', 'Cedar Shakes', 'Coatings & Waterproofing', 'Commercial Roofing', 'Gutter Materials', 'Insulation', 'Metal Roofing', 'Roofing Products', 'Skylights', 'Ventilation Products']
srs_unclassified = []
for o in srs['suppliers']:
    cats = o['categories']; b = o['brand']
    if 'SteepSlopeRoofing' in cats or 'LowSlopeRoofing' in cats:
        kind = SRS_BRAND.get(b) or SRS_ACC.get(b) or ('lowSlopeMembrane' if 'LowSlopeRoofing' in cats and 'SteepSlopeRoofing' not in cats else 'unsorted')
    elif 'RoofingAccessories' in cats:
        kind = SRS_ACC.get(b)
        if not kind: srs_unclassified.append(b); continue
    else: continue
    add('srs', kind, f'{b} ({"steep-slope roofing" if "SteepSlopeRoofing" in cats else "roofing accessories"} supplier)', b, 'company catalogue (Key Suppliers)', srs['fetched_at'], GROUPS['srs'],
        'SRS Key Suppliers page tags the brand by category for the whole SRS network ("each branch\'s inventory varies"); Missoula branch page lists product categories only: ' + ', '.join(SRS_BRANCH_CATS),
        srs['url'], gran='brand', extra={'srsCategories': cats, 'kindBasis': 'editorial, from the manufacturer\'s main roofing product' if kind != 'unsorted' else 'not classified (brand tagged steep-slope, product type not stated)'})
add('srs', 'underlaymentOther', 'TopShield (SRS exclusive brand): synthetic underlayments, ice and water, roof ventilation, nails, repair products, coatings, caulk, matching spray paint', 'TopShield', 'company catalogue', '2026-12-10T01:14:46Z',
    GROUPS['srs'], 'SRS exclusive brand, company-wide', 'https://www.srsdistribution.com/en/products/topshield/', line='TopShield / TopShield PRO / CraftGrade', gran='line')

# ---------------------------------------------------------------- MacArthur (item level, residential)
BRANDS = ['OWENS CORNING', 'CERTAINTEED', 'GRIPRITE', 'ECOSTAR', 'MALARKEY', 'AIRVENT', 'AIR VENT', 'LOMANCO', 'TRUFAST', 'ATLAS', 'IKO', 'GAF', 'TAMKO', 'BRAVA', 'EDCO', 'APOC', 'GMC', 'CSM', 'AJC', 'FANACO',
          'DEKTITE', 'IPS', 'CORAVENT', 'APPLETON', 'CANOPY', 'DAVINCI', 'DECRA', 'JOHNS MANVILLE', 'TARCO', 'POLYGLASS', 'GRACE', 'HENRY', 'KARNAK', 'MULE-HIDE', 'MULEHIDE', 'METAL-ERA', 'OMG', 'OATEY', "O'HAGIN",
          'QUARRIX', 'VERSICO', 'CARLISLE', 'FIRESTONE', 'SOPREMA', 'CMI', 'BOSTITCH', 'HAMILTON', 'F.J. MOORE', 'FJ MOORE', 'SIKA', 'GACO', 'TREMCO', 'ROOFMASTER', 'NATIONAL NAIL', 'SIMPSON', 'ALCO', 'BENJAMIN OBDYKE',
          'ROOFTOP', 'RESISTO', 'WARRIOR', 'TITANIUM', 'STINGER', 'MAX', 'HITACHI', 'METABO', 'SENCO', 'NOVA']
COLOURS = ['RICH MOCHA', 'SNOWMIST', 'RIVERSTONE', 'SANDTONE', 'SUMMER HARVEST', 'BROWNWOOD', 'WILLIAMSBURG SLATE', 'WEATHERED WOOD', 'DRIFTWOOD', 'BARKWOOD', 'SHADOW BLACK', 'ONYX BLACK', 'CHARCOAL GRAY', 'CHARCOAL GREY', 'CHARCOAL', 'BURNT SIENNA', 'MOIRE BLACK', 'SHADOW BROWN', 'BROWNSTONE', 'HEATHERBLEND', 'HEATHER BLEND',
           'PEWTER GRAY', 'PEWTER', 'BIRCH WHITE', 'WHITE', 'BLACK', 'BROWN', 'BRONZE', 'MEDIUM BRONZE', 'TERRA COTTA', 'TAN', 'GRAY', 'GREY', 'GREEN', 'RED', 'BLUE', 'GALVANIZED', 'MILL FINISH', 'CLAY', 'SANDSTONE', 'ALMOND',
           'MATTE BLACK', 'WEATHERED GRAY', 'DOVE GRAY', 'COLONIAL SLATE', 'SLATE', 'DESERT TAN', 'GRANITE', 'SAND', 'IVORY', 'BONE', 'HUNTER GREEN', 'FOREST GREEN']
ALIAS = {'OC': 'Owens Corning', 'OWENS CORNING': 'Owens Corning', 'QE': 'Quality Edge', 'FJM': 'F.J. Moore', 'F.J. MOORE': 'F.J. Moore', 'FJ MOORE': 'F.J. Moore', 'NURAY': 'Nu-Ray Metals', 'AIRVENT': 'Air Vent', 'AIR VENT': 'Air Vent',
         'CERTAINTEED': 'CertainTeed', 'GAF': 'GAF', 'IKO': 'IKO', 'IPS': 'IPS', 'APOC': 'APOC', 'GMC': 'GMC', 'CSM': 'CSM', 'AJC': 'AJC', 'EDCO': 'EDCO', 'OMG': 'OMG', 'CMI': 'CMI', 'TAMKO': 'TAMKO', 'GRIPRITE': 'GripRite',
         'ECOSTAR': 'EcoStar', 'DAVINCI': 'DaVinci Roofscapes', 'NORWESCO': 'Norwesco', 'VARIFORM': 'Variform', 'MAZE': 'Maze Nails', 'KLAUER': 'Klauer', 'ROLLEX': 'Rollex', 'ECCO': 'Ecco', 'CEDUR': 'CeDUR',
         'DEKTITE': 'Dektite', 'CORAVENT': 'Cor-A-Vent', 'MULE-HIDE': 'Mule-Hide', 'MULEHIDE': 'Mule-Hide', 'METAL-ERA': 'Metal-Era', "O'HAGIN": "O'Hagin", 'BRAVA': 'Brava', 'ATLAS': 'Atlas', 'MALARKEY': 'Malarkey',
         'LOMANCO': 'Lomanco', 'TRUFAST': 'TRUFAST', 'FANACO': 'Fanaco', 'APPLETON': 'Appleton', 'CANOPY': 'Canopy', 'DECRA': 'DECRA', 'JOHNS MANVILLE': 'Johns Manville', 'TARCO': 'Tarco', 'POLYGLASS': 'Polyglass',
         'GRACE': 'Grace', 'HENRY': 'Henry', 'KARNAK': 'Karnak', 'OATEY': 'Oatey', 'QUARRIX': 'Quarrix', 'VERSICO': 'Versico', 'CARLISLE': 'Carlisle', 'FIRESTONE': 'Firestone', 'SOPREMA': 'Soprema', 'BOSTITCH': 'Bostitch',
         'HAMILTON': 'Hamilton', 'SIKA': 'Sika', 'GACO': 'Gaco', 'TREMCO': 'Tremco', 'ROOFMASTER': 'RoofMaster', 'NATIONAL NAIL': 'National Nail', 'SIMPSON': 'Simpson', 'ALCO': 'Alco', 'BENJAMIN OBDYKE': 'Benjamin Obdyke',
         'RESISTO': 'Resisto', 'WARRIOR': 'Warrior', 'STINGER': 'Stinger', 'PRIMESOURCE': 'PrimeSource', 'ULTIMATE': None}
BRANDS = [k for k, v in ALIAS.items() if v]
def mac_brand(n):
    u = n.upper().lstrip('# ').replace('  ', ' ')
    for b in sorted(BRANDS, key=len, reverse=True):
        if u.startswith(b + ' ') or u.startswith(b + '-') or u == b: return ALIAS[b]
    return None
def mac_colour(n):
    u = re.sub(r'\([^)]*\)|#\S+', ' ', n.upper()); u = re.sub(r'\s+', ' ', u).strip()
    for c in sorted(COLOURS, key=len, reverse=True):
        if re.search(r'(^|[ /-])' + re.escape(c) + r'( |$)', u): return c.title()
    return None
MAC_RULES = [  # (path fragment, kind) first match wins
    ('shingle-asphalt-3-tab', 'threeTab'), ('shingle-asphalt-', 'architectural'), ('shingle-hip-ridge', 'shingleCap'), ('shingle-starter-strip', 'starter'),
    ('composite-shingle-shake-slate', 'compositeShingle'), ('roofing-tiles-clay-slate-accessories', 'tileAccessory'), ('roofing-tiles-clay-slate', 'roofTile'),
    ('underlayment-asphalt-', 'felt'), ('underlayment-ice-water', 'iceWater'), ('underlayment-roofing-synthetic', 'synthetic'), ('underlayment-slip-sheet', 'slipSheet'), ('underlayment-rosin-paper', 'slipSheet'),
    ('roofing-ridge-vent', 'ridgeVent'), ('steep-slope-venting/', 'roofVent'),
    ('drip-edge', 'dripEdge'), ('residential-w-valley', 'valley'), ('residential-roll-flashing', 'valley'), ('step-flashing', 'stepFlashing'), ('pipe-flashing', 'pipeFlashing'),
    ('steep-slope-metal-edge/', 'flashing'), ('steep-slope-pipe-flashings/', 'pipeFlashing'),
    ('nails-coil', 'roofingNail'), ('nails-hand', 'roofingNail'), ('nails-metal-cap', 'roofingNail'), ('nails-plastic-cap', 'roofingNail'), ('roofing-staples', 'roofingNail'),
    ('steep-slope-fasteners/', 'fastener')]
MAC_SKIP = ('steep-slope-roof-accessories/', 'steep-slope-roofing-shingle-items/')   # hand tools, fall protection, nail guns: not roof materials
mac_skipped = collections.Counter(); mac_n = 0; mac_pages = []
mp = P('parsed/macarthur-residential-roofing.jsonl')
mac_fetched = None
if os.path.exists(mp):
    for l in open(mp):
        d = json.loads(l); mac_fetched = d['fetched_at']; mac_pages.append(d['page'])
        for i in d['items']:
            path = i['url'].split('residential-roofing/', 1)[-1]
            if path.startswith(MAC_SKIP): mac_skipped[path.split('/')[1]] += 1; continue
            kind = next((k for frag, k in MAC_RULES if frag in path), 'unsorted')
            nm = html.unescape(i['name']).strip()
            br = mac_brand(nm); col = mac_colour(nm) if kind in ('threeTab', 'architectural', 'shingleCap', 'starter', 'compositeShingle', 'roofTile', 'dripEdge', 'flashing', 'valley', 'stepFlashing', 'roofVent', 'pipeFlashing') else None
            add('macarthur', kind, nm, br, 'company catalogue', d['fetched_at'], GROUPS['macarthur'],
                'MacArthur Co. online catalogue (company-wide; no branch stock shown; items not buyable online, no prices)', 'https://www.macarthurco.com' + i['url'], colors=[col] if col else None,
                gran='item', sku=i['itemNo'], extra={'siteCategory': path.split('/')[0] + '/' + path.split('/')[1], 'unit': i.get('salesPriceUnitOfMeasure')})
            mac_n += 1
# commercial roofing: aggregated per sub-category
cp = P('parsed/macarthur-commercial-roofing.jsonl'); mac_comm = collections.OrderedDict(); comm_fetched = None
if os.path.exists(cp):
    for l in open(cp):
        d = json.loads(l); comm_fetched = d['fetched_at']
        for i in d['items']:
            parts = i['url'].split('commercial-roofing/', 1)[-1].split('/')
            key = '/'.join(parts[:2]) if len(parts) > 2 else parts[0]
            if re.search(r'caulk-gun|safety|clothing|gloves|brush|roller|mop|hand-tools|tarps|sheeting|pavers|ladder|low-slope-roofing-misc', key): mac_skipped['commercial:' + key.split('/')[-1]] += 1; continue
            c = mac_comm.setdefault(key, {'n': 0, 'ex': []}); c['n'] += 1
            if len(c['ex']) < 3: c['ex'].append(html.unescape(i['name']).strip())
    for key, c in mac_comm.items():
        k = 'lowSlopeMembrane'
        if re.search(r'insul|iso|cover-board|gypsum|dens', key): k = 'roofInsulation'
        elif re.search(r'drain|scupper', key): k = 'drain'
        elif re.search(r'fastener|plate|screw', key): k = 'fastener'
        elif re.search(r'coating|sealant|adhesive|primer|cement|mastic|caulk', key): k = 'sealant'
        elif re.search(r'flashing|metal|edge|coping|trim', key): k = 'flashing'
        elif re.search(r'vent', key): k = 'roofVent'
        elif re.search(r'skylight|hatch', key): k = 'skylight'
        add('macarthur', k, f'Commercial roofing: {key.replace("-", " ")} ({c["n"]} items)', None, 'company catalogue', comm_fetched, GROUPS['macarthur'],
            'MacArthur Co. commercial-roofing catalogue (company-wide, summarised per sub-category, not per SKU); no prices', 'https://www.macarthurco.com/commercial-roofing',
            gran='category', extra={'itemCount': c['n'], 'exampleItems': c['ex'], 'siteCategory': key})

# ---------------------------------------------------------------- write outputs
json.dump({'generated_by': 'scripts/build.py', 'priceNote': NOTE, 'count': len(products), 'products': products}, open(P('products.json'), 'w'), indent=1)
by = collections.defaultdict(list)
for p in products:
    for s in p['carriedBy']: by[s].append(p)
for g, slugs in GROUPS.items():
    cmp = {'company': g, 'branches': []}
    for s in slugs:
        su = SUP[s]; ps = by[s]
        cmp['branches'].append({'slug': s, 'name': su['name'], 'website': su.get('website'), 'productCount': len(ps),
                                'kinds': dict(sorted(collections.Counter(p['kind'] for p in ps).items())),
                                'sources': sorted({p['sourceUrl'] for p in ps})[:12], 'pricingStatus': 'private'})
    if g == 'srs': cmp['branchPageCategories'] = SRS_BRANCH_CATS; cmp['unclassifiedAccessoryBrandsNotAsProducts'] = sorted(set(srs_unclassified))
    if g == 'bfs': cmp['branchPageProductStatements'] = {k: v['offers'] for k, v in bfs['branches'].items()}
    if g == 'macarthur': cmp['residentialPagesCrawled'] = len(mac_pages); cmp['residentialItemsKept'] = mac_n; cmp['residentialToolsExcluded'] = dict(mac_skipped); cmp['commercialSubcategories'] = len(mac_comm)
    json.dump(cmp, open(P(f'{g}.json'), 'w'), indent=1)
mapping = {'studioTaxonomySource': 'handoffs/studio-lab/site/js/materials-taxonomy.js (not edited)',
           'existingKindsUsed': sorted({p['kind'] for p in products} & EXISTING),
           'proposedKinds': {k: {'proposedType': v[0], 'typeIsNew': v[1], 'label': v[2], 'layer': v[3], 'why': v[4], 'products': sum(1 for p in products if p['kind'] == k)} for k, v in PROPOSED.items() if any(p['kind'] == k for p in products)},
           'proposedNewTypes': {k: {'project': v[0], 'label': v[1]} for k, v in NEW_TYPES.items()},
           'kindToExistingTypeNote': 'Existing kinds keep their type: architectural/threeTab/panel/.. as in the taxonomy. Proposed kinds point at an existing (empty) studio type where one fits, otherwise a new type id.',
           'skippedAsNotMaterials': dict(mac_skipped)}
json.dump(mapping, open(P('mapping.json'), 'w'), indent=1)
print(len(products), 'products'); print(collections.Counter(p['kind'] for p in products).most_common())
