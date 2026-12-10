"""Home Depot roofing / roof-exterior product -> studio kind (and type, project).

KINDS is the single table behind mapping.json: kind -> type, project, studio layer, coverage rule, and whether the kind
already exists in handoffs/studio-lab/site/js/materials-taxonomy.js ("existing") or is proposed here. Types that the
taxonomy already has but with kinds: [] get proposed kinds; four extra types (roofTools, skylights, soffit, fascia) and
one extra project (exterior) are proposed for categories the taxonomy has no home for. materials-taxonomy.js is NOT edited.

classify(captured_categories, hierarchy, label) -> kind, or None for a product that is not roofing material
(samples, reports, and category-listing noise such as mops); the reason is returned by exclusion_reason().
"""
import re

# kind: (type, project, layer, coverage rule, existing)
_K = [
    # --- existing kinds (already in the taxonomy)
    ('architectural', 'architectural', 'roof', 'covering', 'sqft', 1),
    ('threeTab', 'threeTab', 'roof', 'covering', 'sqft', 1),
    ('panel', 'ribbed', 'roof', 'covering', 'sqft', 1),
    ('proRib', 'ribbed', 'roof', 'covering', 'sqft', 1),
    ('corrugated', 'corrugated', 'roof', 'covering', 'sqft', 1),
    ('standingSeam', 'standingSeam', 'roof', 'covering', 'sqft', 1),
    ('stoneCoated', 'stoneCoated', 'roof', 'covering', 'sqft', 1),
    ('cedar', 'cedar', 'roof', 'covering', None, 1),
    ('shingleCap', 'hipRidge', 'accessories', 'ridgeCap', 'lf', 1),
    ('metalCap', 'metalCap', 'accessories', 'ridgeCap', 'lf', 1),
    ('starter', 'starter', 'accessories', 'starter', 'lf', 1),
    ('dripEdge', 'dripEdge', 'accessories', 'dripEdge', 'lf', 1),
    ('rakeTrim', 'dripEdge', 'accessories', 'dripEdge', 'lf', 1),
    ('valley', 'valley', 'accessories', 'valley', 'lf', 1),
    ('ridgeVent', 'ridgeVent', 'accessories', 'ridgeVent', 'lf', 1),
    ('closure', 'ridgeVent', 'accessories', None, None, 1),
    ('synthetic', 'synthetic', 'underlayment', 'underlayment', 'sqft', 1),
    ('felt', 'felt', 'underlayment', 'underlayment', 'sqft', 1),
    ('baseSheet', 'felt', 'underlayment', 'underlayment', 'sqft', 1),
    ('iceWater', 'iceWater', 'underlayment', 'iceWater', 'sqft', 1),
    ('flashingTape', 'flashingTape', 'underlayment', None, None, 1),
    ('gutterApron', 'gutterApron', 'gutters', 'dripEdge', 'lf', 1),
    # --- proposed kinds for types that exist with kinds: []
    ('rollRoofing', 'rollRoofing', 'roof', None, 'sqft', 0),          # mineral-surface and asphalt roll roofing, cap and base sheets
    ('modBitRoll', 'rollRoofing', 'roof', None, 'sqft', 0),           # modified-bitumen (APP/SBS) membrane rolls
    ('singlePly', 'rollRoofing', 'roof', None, 'sqft', 0),            # EPDM / TPO / PVC single-ply membrane
    ('clayTile', 'tileSlate', 'roof', None, 'sqft', 0),
    ('slate', 'tileSlate', 'roof', None, 'sqft', 0),
    ('stepFlashing', 'flashing', 'accessories', None, None, 0),
    ('pipeBoot', 'flashing', 'accessories', None, None, 0),           # vent pipe flashing, roof jacks, pitch pans
    ('wallFlashing', 'flashing', 'accessories', None, 'lf', 0),       # apron, L, headwall, kickout, window and Z flashing
    ('rollFlashing', 'flashing', 'accessories', None, 'lf', 0),       # aluminum / steel flashing by the roll
    ('metalTrim', 'flashing', 'accessories', None, 'lf', 0),          # gable, rake and endwall trim for metal panels
    ('flashingMisc', 'flashing', 'accessories', None, None, 0),
    ('boxVent', 'roofVents', 'accessories', None, None, 0),           # static / louver / slant-back
    ('turbineVent', 'roofVents', 'accessories', None, None, 0),
    ('poweredVent', 'roofVents', 'accessories', None, None, 0),       # roof-mount power and solar attic fans
    ('gableVent', 'roofVents', 'accessories', None, None, 0),
    ('soffitVent', 'roofVents', 'accessories', None, None, 0),
    ('ventMisc', 'roofVents', 'accessories', None, None, 0),
    ('coilNails', 'nails', 'accessories', None, None, 0),
    ('handNails', 'nails', 'accessories', None, None, 0),
    ('capNails', 'nails', 'accessories', None, None, 0),
    ('roofScrews', 'nails', 'accessories', None, None, 0),            # roofing / metal-roofing screws
    ('roofCement', 'sealants', 'accessories', None, None, 0),
    ('roofSealant', 'sealants', 'accessories', None, None, 0),
    ('roofCoating', 'sealants', 'accessories', None, None, 0),
    ('roofAdhesive', 'sealants', 'accessories', None, None, 0),
    ('roofFabric', 'sealants', 'accessories', None, None, 0),
    ('plasticPanel', 'corrugated', 'roof', 'covering', 'sqft', 0),    # polycarbonate / PVC / fiberglass panels
    ('gutter', 'gutterSystems', 'gutters', None, 'lf', 0),
    ('downspout', 'gutterSystems', 'gutters', None, 'lf', 0),
    ('gutterFitting', 'gutterSystems', 'gutters', None, None, 0),
    ('gutterHardware', 'gutterSystems', 'gutters', None, None, 0),
    ('splashBlock', 'gutterSystems', 'gutters', None, None, 0),
    ('gutterSealant', 'gutterSystems', 'gutters', None, None, 0),
    ('gutterTool', 'gutterSystems', 'gutters', None, None, 0),
    ('gutterGuard', 'gutterGuards', 'gutters', None, 'lf', 0),
    # --- proposed types for categories the taxonomy has no home for
    ('roofTool', 'roofTools', 'exterior', None, None, 0),
    ('roofSafety', 'roofTools', 'exterior', None, None, 0),
    ('skylight', 'skylights', 'exterior', None, None, 0),
    ('solarTube', 'skylights', 'exterior', None, None, 0),
    ('skylightFlashing', 'skylights', 'exterior', None, None, 0),
    ('skylightAccessory', 'skylights', 'exterior', None, None, 0),
    ('soffitPanel', 'soffit', 'exterior', None, 'sqft', 0),
    ('soffitTrim', 'soffit', 'exterior', None, 'lf', 0),
    ('fasciaBoard', 'fascia', 'exterior', None, 'lf', 0),
]
KINDS = {k: dict(type=t, project=pr, layer=ly, cov=cv, existing=bool(ex)) for k, t, pr, ly, cv, ex in _K}
NEW_TYPES = {  # types that are not in materials-taxonomy.js today
    'roofTools': dict(label='Roofing tools', project='exterior', blurb='Hoists, bending tools, safety gear, roofing tape and fastening tools.'),
    'skylights': dict(label='Skylights', project='exterior', blurb='Fixed and vented skylights, solar tubes, flashing kits and shades.'),
    'soffit': dict(label='Soffit', project='exterior', blurb='Vented and solid soffit panels and soffit trim.'),
    'fascia': dict(label='Fascia', project='exterior', blurb='Fascia board and trim.'),
}
NEW_PROJECTS = {'exterior': dict(label='Roof exterior', blurb='Skylights, soffit, fascia and roofing tools.')}

R = lambda p: re.compile(p, re.I)
_SAMPLE = R(r'\bsample\b|quickmeasure|measure report|gift card|e-?book')
_NOISE = R(r'mop\b|satellite|tarpaulin|solar panel mount|car\b|hardwood|laminate floor|ladder hoist section|poly ?tarp|sofa|vinyl floor')
_DUCTFAN = R(r'inline duct|wall[- ]mount|duct fan|bathroom|window fan|garage fan|greenhouse|dryer|range hood|exhaust hood')


def exclusion_reason(cats, hier, label):
    if _SAMPLE.search(label):
        return 'sample or report, not a material'
    if 'Fascia' in cats[:1] and R(r'baseboard|outside siding corner|inside corner|window trim|casing').search(label) and not R(r'fascia').search(label):
        return 'interior or siding trim listed under Fascia, not fascia'
    if 'Roofing Tools' in cats and _NOISE.search(label):
        return 'unrelated item in the Roofing Tools listing'
    if _DUCTFAN.search(label) and not re.search(r'roof mount|roof-mount|attic', label, re.I):
        return 'duct / wall fan, not a roof vent'
    if re.search(r'inline duct fan|wall[- ]mount', label, re.I):
        return 'duct / wall fan, not a roof vent'
    return None


def classify(cats, hier, label):
    L = label
    sub = hier[-1] if hier else ''
    top = ' > '.join(hier[1:])
    c0 = cats[0]
    if exclusion_reason(cats, hier, label):
        return None
    # ---- label-led rules that win over the listing the product was found in
    if R(r'gutter guard|gutter screen|leaf guard|gutter cover|micro ?mesh|leaf ?filter|gutter helmet|leaf catcher|leaf strainer').search(L): return 'gutterGuard'
    if c0 == 'Skylights':
        if 'Flashing Kits' in sub: return 'skylightFlashing'
        if 'Solar Tubes' in sub: return 'solarTube'
        if 'Fixed' in sub or 'Vented' in sub: return 'skylight'
        return 'skylightAccessory'
    if 'Siding Trim' in top and c0 != 'Fascia' and not R(r'soffit|fascia').search(L):
        return 'soffitTrim'
    if R(r'soffit').search(L) and not R(r'soffit vent|eave vent|dormer|under eave|louver').search(L) or c0 == 'Soffit':
        if R(r'fascia').search(L): return 'fasciaBoard'
        if R(r'soffit (exhaust )?vent|eave vent').search(L): return 'soffitVent'
        if R(r'soffit') .search(L) and not R(r'j-?channel|h-?channel|trim|frieze|channel|corner').search(L): return 'soffitPanel'
        return 'soffitTrim'
    if c0 == 'Fascia' or R(r'\bfascia\b').search(L):
        return 'fasciaBoard'
    if R(r'drip edge|drip-edge').search(L) and not R(r'tool|bender|folding|bending').search(L): return 'rakeTrim' if R(r'rake').search(L) else 'dripEdge'
    # ---- by listing
    if c0 == 'Roof Shingles':
        if R(r'hip\s*(and|&)\s*ridge|ridge cap|hip/ridge|ridge shingle|seal-a-ridge|z ridge').search(L): return 'shingleCap'
        if R(r'starter|woodstart|leading edge|eaveguard start|starter-?match').search(L): return 'starter'
        if R(r'3[- ]?tab|three[- ]tab').search(L): return 'threeTab'
        if R(r'cedar|shake').search(L) and not R(r'laminat|architectural|designer|armour shake|premium asphalt').search(L): return 'cedar'
        return 'architectural'
    if c0 == 'Roof Underlayments':
        if R(r'starter').search(L): return 'starter'
        if R(r'crown repair|chimney').search(L): return 'roofCoating'
        if R(r'sealant tape|flashing tape|zero flash|tape\b|flashing barrier|self-healing flashing|euroband|waterproofing fabric').search(L) and not R(r'ice and water|ice & water').search(L[:40]) or R(r'zero flash|sealant tape').search(L): return 'flashingTape'
        if R(r'ice\s*(and|&)\s*(water|storm)|peel|self[- ]adher|self[- ]adhesive|self[- ]seal|leak barrier|blueskin|eaveguard|winterguard|weatherwatch|stormguard|topshield|bituthene|modified bitumen|waterproofing|weatherlock').search(L): return 'iceWater'
        if R(r'synthetic|deck[- ]?defense|deck[- ]?armor|titanium|tiger ?paw|rhino|feltbuster|exo\d|polypropylene|roof runner|tyvek|breathable|proarmor|versashield|shingle-mate|pro synthetic|underlayment roll').search(L) and not R(r'\bfelt\b').search(L): return 'synthetic'
        if R(r'felt|#\s?15|#\s?30|15 lb|30 lb|\b15\b|\b30\b').search(L): return 'felt'
        if R(r'base').search(L): return 'baseSheet'
        return 'synthetic'
    if c0 == 'Roll Roofing':
        if R(r'epdm|tpo|pvc|single[- ]ply').search(L): return 'singlePly'
        if R(r'modified|tri-ply|app\b|sbs|self-adhering|liberty|blueskin|cap sheet|base sheet|membrane').search(L): return 'modBitRoll'
        return 'rollRoofing'
    if c0.startswith('Roof Flashing'):
        if 'Drip Edge' in sub: return 'rakeTrim' if R(r'rake').search(L) else 'dripEdge'
        if R(r'valley').search(L): return 'valley'
        if R(r'step flash|flashing shingle|pre-bent').search(L) or 'Step Flashing' in sub and R(r'\d\s*in\.\s*x\s*\d+\s*in\.\s*(galv|alum|brown|black)').search(L): return 'stepFlashing'
        if 'Vent Pipe' in sub or R(r'pipe flash|roof jack|pitch pan|pipe boot|boot\b|vent pipe|plumbing vent').search(L): return 'pipeBoot'
        if R(r'roll flashing|flashing roll|aluminum flashing|flashing sheet|roll\b').search(L): return 'rollFlashing'
        if R(r'kickout|diverter|apron|90°|l flashing|headwall|wall flash|window|z bar|z-bar|counter|transition|drip cap|sidewall|endwall').search(L): return 'wallFlashing'
        if 'Roll Flashing' in sub: return 'rollFlashing'
        return 'flashingMisc'
    if c0.startswith('Roof Panels'):
        if 'Plastic' in sub or R(r'polycarbonate|fiberglass panel|pvc panel|plastic').search(L): return 'plasticPanel'
        if R(r'gutter guard|micro ?mesh').search(L): return 'gutterGuard'
        if R(r'flashing roll|roll flashing|flashing sheet|flashing, ').search(L) or R(r'aluminum roof panel .*flashing|metal flashing roll').search(L): return 'rollFlashing'
        if R(r'screw').search(L) and not R(r'panel').search(L): return 'roofScrews'
        if R(r'closure strip|foam').search(L): return 'closure'
        if R(r'ridge cap').search(L): return 'metalCap'
        if 'Panel Accessories' in sub or R(r'gable|endwall|sidewall|rake|wall connector|eave|trim|outside corner|j-channel|flashing').search(L) and not R(r'\bpanel\b').search(L): return 'metalTrim'
        if R(r'asphalt').search(L) or 'Asphalt' in sub: return 'rollRoofing'
        if R(r'stone[- ]coated|decra|gerard').search(L): return 'stoneCoated'
        if R(r'standing seam|snap[- ]lock|snaplock|pro-?snap|clip').search(L): return 'standingSeam'
        if R(r'corrugat').search(L): return 'corrugated'
        if R(r'pro-?rib').search(L): return 'proRib'
        return 'panel'
    if c0 == 'Roof Vents':
        if 'Ridge Vents' in sub: return 'ridgeVent'
        if 'Roof Turbines' in sub or R(r'turbine|whirlybird|wind driven').search(L): return 'turbineVent'
        if 'Roof Mount Attic Fan' in top or R(r'attic fan|power(ed)? vent|solar attic|exhaust fan').search(L): return 'poweredVent'
        if 'Soffit Vents' in top or R(r'soffit vent|under eave|dormer vent|eave vent').search(L): return 'soffitVent'
        if R(r'gable').search(L): return 'gableVent'
        if R(r'roof jack|pipe flashing|pipe boot|vent pipe flash').search(L): return 'pipeBoot'
        if 'Static' in sub or R(r'box vent|slant|louver|low[- ]profile|static|roof vent|roof cap|vent cap').search(L): return 'boxVent'
        return 'ventMisc'
    if c0.startswith('Commercial Roofing'):
        if 'Roof Cement' in sub: return 'roofCement'
        if 'Roof Sealants' in sub: return 'roofSealant'
        if 'Roof Coatings' in sub: return 'roofCoating'
        if 'Adhesives' in sub: return 'roofAdhesive'
        if 'Fabric' in sub: return 'roofFabric'
        return 'roofSealant'
    if c0 == 'Roofing Nails':
        if R(r'screw').search(L): return 'roofScrews'
        if R(r'coil').search(L): return 'coilNails'
        if R(r'cap').search(L) and R(r'nail').search(L): return 'capNails'
        return 'handNails'
    if c0 == 'Roofing Tools':
        if R(r'roofing tape|butyl|seam tape|flashing tape').search(L): return 'flashingTape'
        if R(r'screw').search(L): return 'roofScrews'
        if R(r'safety|harness|cable|anchor|fall').search(L): return 'roofSafety'
        return 'roofTool'
    if c0.startswith('Gutter Systems'):
        if 'Gutter Guards' in sub or 'Guards' in sub: return 'gutterGuard'
        if 'Downspouts' in sub: return 'downspout'
        if 'Splash' in sub: return 'splashBlock'
        if 'Sealants' in sub: return 'gutterSealant'
        if 'Tools' in sub: return 'gutterTool'
        if 'Hardware' in sub: return 'gutterHardware'
        if 'Fittings' in sub: return 'gutterFitting'
        if 'Gutters' in sub:
            return 'gutterApron' if R(r'gutter apron').search(L) else 'gutter'
    return None
