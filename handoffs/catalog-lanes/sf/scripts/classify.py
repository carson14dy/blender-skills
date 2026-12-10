"""Rule classifier: Home Depot #4301 product -> studio kind. Pure functions, deterministic.
Order: name/category rules only. The studio catalog v2 kind (if any) is recorded separately and disagreements are listed in mapping.json."""
import re
from taxonomy import KINDS

def has(s, pat): return re.search(pat, s, re.I) is not None

def classify(name, category, sub, existing_kind=None):
    """Return (kind, rule). `category` is the short category (before ' ('), `sub` the subcategory."""
    n = name
    # off-topic listings under roofing/gutter categories
    if has(n, r'wind turbine generator|dc motor kit|baseboard|wall base|wall trim|moulding|molding|satellite|led strip|pennant|car door|floor cleaning|mop\b|solar panel mount|banner'):
        return 'nonRoofItem', 'off-topic name'
    c = category.split(' (')[0]
    if c == 'Roof Shingles':
        if has(n, r'combo'): return 'architectural', 'name: shingle combo kit'
        if has(n, r'hip\s*(and|&)\s*ridge|ridge cap|seal-a-ridge|ridgecrest|timbertex|shadow ridge'): return 'shingleCap', 'name: ridge cap'
        if has(n, r'starter|quickstart|pro-start'): return 'starter', 'name: starter'
        if has(n, r'3-tab|three.tab|royal sovereign|marathon'): return 'threeTab', 'name: 3-tab'
        return 'architectural', 'shingle default'
    if c == 'Roof Underlayments':
        if has(n, r'ice\s*(and|&)\s*water|water shield|storm\s?guard|weathertight|blueskin (rf|pe|sa)|ice.*guard'): return 'iceWater', 'name: ice & water'
        if has(n, r'tape|sealant|trowelable|chimney crown|zero flash|flashing barrier'): return ('roofCement' if has(n, r'trowelable|crown') else 'flashingTape'), 'name: tape/sealant'
        if has(n, r'leak barrier|peel and stick|self.adher|self-heal'): return 'iceWater', 'name: self-adhered'
        if has(n, r'base sheet'): return 'baseSheet', 'name: base sheet'
        if has(n, r'synthetic'): return 'synthetic', 'name: synthetic'
        if has(n, r'felt|#15|#30|tar paper|asphalt-saturated|rosin'): return 'felt', 'name: felt'
        return 'synthetic', 'underlayment default'
    if c == 'Roll Roofing':
        if has(n, r'ice and water|ice & water'): return 'iceWater', 'name: ice & water'
        if has(n, r'base sheet'): return 'baseSheet', 'name: base sheet'
        if has(n, r'epdm|single-ply'): return 'rollMembrane', 'name: EPDM'
        if has(n, r'granul|mineral|cap sheet|cap roll'): return 'rollMineral', 'name: granular/cap'
        return 'rollSmooth', 'roll default'
    if c == 'Roof Flashing':
        if has(n, r'gutter apron'): return 'gutterApron', 'name: gutter apron'
        if has(n, r'chimney flashing|chimney kit'): return 'chimneyFlashing', 'name: chimney'
        if has(n, r'tape'): return 'flashingTape', 'name: tape'
        if has(n, r'kickout|water diverter'): return 'kickoutFlashing', 'name: kickout'
        if has(n, r'valley'): return 'valley', 'name: valley'
        if has(n, r'drip edge|eave trim|rake'): return ('rakeTrim' if has(n, r'rake') else 'dripEdge'), 'name: drip/rake'
        if 'Vent Pipe' in sub or has(n, r'pipe (boot|flashing)|vent pipe|service entrance|\bSE\b|mast'): return 'pipeFlashing', 'sub/name: pipe'
        if has(n, r'step flashing|preformed shingle|pre-bent|apron flashing') or 'Step' in sub:
            return ('wallFlashing' if has(n, r'apron') else 'stepFlashing'), 'sub: step'
        if has(n, r'z bar|z-bar|window cap|ledger|ridge cap|wall'): return 'wallFlashing', 'name: wall/z/cap'
        if 'Drip Edge' in sub: return 'dripEdge', 'sub: drip edge'
        return 'rollFlashing', 'flashing default (roll)'
    if c == 'Roof Panels & Metal Roofing':
        if 'Asphalt' in sub: return 'threeTab', 'sub: asphalt panels'
        if 'Plastic' in sub: return 'plasticPanel', 'sub: plastic panels'
        if has(n, r'closure'): return 'closure', 'name: closure'
        if has(n, r'gutter guard|micro mesh'): return 'gutterGuard', 'name: gutter guard'
        if has(n, r'de-icing|heat cable'): return 'roofTool', 'name: de-icing'
        if has(n, r'flashing sheet|roof flashing|flashing roll|metal flashing|aluminum roof panel .*flashing|sealing windows|0\.0\d+\s*in'): return 'rollFlashing', 'name: flashing sheet'
        if has(n, r'ridge cap'): return 'metalCap', 'name: ridge cap'
        if has(n, r'gable|rake'): return 'rakeTrim', 'name: gable/rake'
        if has(n, r'endwall|sidewall|wall connector|flash'): return 'wallFlashing', 'name: endwall/sidewall'
        if 'Accessories' in sub: return 'wallFlashing', 'sub: panel accessories'
        if has(n, r'stone.?coated'): return 'stoneCoated', 'name: stone-coated'
        if has(n, r'standing seam'): return 'standingSeam', 'name: standing seam'
        if has(n, r'pro-?snap'): return 'proSnap', 'name: Pro-Snap'
        if has(n, r'pro-?rib'): return 'proRib', 'name: Pro-Rib'
        if has(n, r'corrugated'): return 'corrugated', 'name: corrugated'
        return 'panel', 'metal panel default'
    if c == 'Commercial Roofing':
        if has(n, r'\btape\b'): return 'flashingTape', 'name: tape'
        if 'Cement' in sub and has(n, r'combo|kit|set\b'): return 'roofCement', 'sub: cement kit'
        if 'Fabric' in sub or has(n, r'fabric|reinforcing membrane|weave'): return 'roofFabric', 'sub/name: fabric'
        if 'Adhesive' in sub or has(n, r'adhesive|primer'): return 'roofAdhesive', 'sub/name: adhesive/primer'
        if 'Coating' in sub or has(n, r'coating|sealer'): return 'roofCoating', 'sub/name: coating'
        if 'Cement' in sub: return 'roofCement', 'sub: cement'
        return 'roofSealant', 'sub: sealant'
    if c == 'Roof Vents':
        if has(n, r'soffit') and not has(n, r'vent|fan|louver'): return 'soffit', 'name: soffit panel'
        if 'Siding Trim' in sub: return 'soffit', 'sub: siding trim (soffit)'
        if 'Ridge' in sub: return 'ridgeVent', 'sub: ridge vents'
        if 'Turbine' in sub: return 'turbineVent', 'sub: turbines'
        if 'Attic Fans' in sub or has(n, r'exhaust fan|attic fan|bath fan|solar.*(fan|ventilator)'): return 'powerVent', 'sub/name: powered fan'
        if 'Soffit' in sub: return 'soffitVent', 'sub: soffit vents'
        return 'staticVent', 'static vent default'
    if c == 'Roofing Tools':
        if has(n, r'\btape\b|seam tape|cover strip'): return 'flashingTape', 'name: tape'
        if has(n, r'nail') and not has(n, r'nailer|nail gun|puller|remov|installer|pry|hopper|hammer|nail slot|pickup|roller|magnet'): return 'roofingNail', 'name: nail'
        if has(n, r'screw|fastener|washer') and not has(n, r'snow guard'): return 'roofScrew', 'name: screw/fastener'
        return 'roofTool', 'tools default'
    if c == 'Gutter Systems':
        if has(n, r'fascia fixer|gutter bracket|gutter hanger') and 'Tools' in sub: return 'gutterHardware', 'name: hanger/bracket'
        if 'Splash' in sub: return 'splashBlock', 'sub: splash blocks'
        if 'Tools' in sub: return 'gutterTool', 'sub: gutter tools'
        if 'Sealants' in sub:
            return ('gutterSealant' if has(n, r'sealant|caulk|solvent|seam sealer|seamermate \d|^seamermate') and not has(n, r'^\d+ in\..*seamers') else 'gutterFitting'), 'sub/name: gutter sealant'
        if 'Guards' in sub:
            if has(n, r'cleaning tool|cleaner|hole punch'): return 'gutterTool', 'name: cleaning tool'
            if has(n, r'extension hinge|downspout extension'): return 'downspout', 'name: extension'
            return 'gutterGuard', 'sub: guards'
        if 'Downspouts' in sub: return 'downspout', 'sub: downspouts'
        if 'Hardware' in sub:
            return ('downspout' if has(n, r'downspout extension|extension.*drain pipe|drain pipe') else 'gutterHardware'), 'sub: hardware'
        if 'Fittings' in sub: return 'gutterFitting', 'sub: fittings'
        if 'Gutters' == sub or sub.endswith('Gutters'):
            return ('gutterFitting' if has(n, r'end cap|miter|outlet only|connector') and not has(n, r'\d+\s*ft') else 'gutter'), 'sub: gutters'
        return 'gutter', 'gutter default'
    if c == 'Skylights':
        if 'Flashing' in sub: return 'skylightFlashing', 'sub: flashing kits'
        if 'Accessories' in sub: return 'skylightAccessory', 'sub: accessories'
        if 'Solar Tubes' in sub: return 'solarTube', 'sub: solar tubes'
        if 'Vented' in sub: return 'ventedSkylight', 'sub: vented'
        return 'fixedSkylight', 'sub: fixed'
    if c == 'Soffit': return 'soffit', 'category: soffit'
    if c == 'Fascia':
        if has(n, r'drip edge'): return 'dripEdge', 'name: drip edge'
        return 'fascia', 'category: fascia'
    return 'nonRoofItem', 'no rule'
