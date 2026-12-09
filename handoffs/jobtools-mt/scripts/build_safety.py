#!/usr/bin/env python3
"""Step 3. Safety and crew rules -> catalog/jobtools/safety.json   (no network needed to build)

  python3 -I scripts/build_safety.py [SITE_DIR]
  python3 -I scripts/build_safety.py --fetch     # refresh cache/ (eCFR xml + Owens Corning pdfs) used by the quote check test

Quotes were copied from pages read on the build date (eCFR XML as of 2024-12-31 version request; Owens Corning PDFs).
Numbers: Illustrative = example defaults the owner replaces; Inferred = public sources that disagree, shown as a range.
"""
import math
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from jt_common import ROOT, UA, src, write_json, out_dir  # noqa: E402

TODAY = os.environ.get('JT_TODAY', '2026-12-09')
CACHE = os.path.join(ROOT, 'cache')
ECFR = 'https://www.ecfr.gov/current/title-29/subtitle-B/chapter-XVII/part-1926/subpart-M/section-'
OC_BULLETIN = 'https://www.owenscorning.com/dms/10022497'
OC_OAKRIDGE = 'https://www.owenscorning.com/dms/10003280'
FETCH_URLS = {
    'ecfr_501.xml': 'https://www.ecfr.gov/api/versioner/v1/full/2024-12-31/title-29.xml?part=1926&section=1926.501',
    'ecfr_500.xml': 'https://www.ecfr.gov/api/versioner/v1/full/2024-12-31/title-29.xml?part=1926&section=1926.500',
    'ecfr_502.xml': 'https://www.ecfr.gov/api/versioner/v1/full/2024-12-31/title-29.xml?part=1926&section=1926.502',
    'oc_10022497.pdf': OC_BULLETIN, 'oc_10003280.pdf': OC_OAKRIDGE}

SQ = 'Illustrative'


def val(value, unit, label, source, note='', lo=None, hi=None, fetched_at=TODAY):
    """A number with its label. Unknown is None (and the note says why); lo/hi are the range where sources disagree."""
    d = {'value': value, 'unit': unit, 'valueLabel': label, 'source': source, 'fetched_at': fetched_at, 'note': note}
    if lo is not None or hi is not None:
        d['range'] = [lo, hi]
    return d


def rule(rid, cite, title, text, section):
    return {'id': rid, 'cite': cite, 'title': title, 'text': text, 'url': ECFR + section, 'source': src('eCFR, 29 CFR ' + cite, ECFR + section),
            'status': 'confirmed', 'valueLabel': 'Measured', 'fetched_at': TODAY,
            'note': 'Quoted from the eCFR text read on the build date; the federal rule is the floor, a state plan or the crew\'s own plan may be stricter.'}


def pitch_factor_table():
    return [{'rise': r, 'factor': round(math.sqrt(1 + (r / 12) ** 2), 4)} for r in range(0, 19)]


def build_doc():
    dumpsters_src = [
        src('Budget Dumpster size pages (10, 20, 30, 40 yard)', 'https://www.budgetdumpster.com/budget-dumpster-sizes/ten-yard-dumpster.php'),
        src('IKO: Proper dumpster size for roofing and asphalt shingle disposal', 'https://www.iko.com/na/blog/dumpster-size-for-roofing/'),
        src('GAF: choosing the right-sized roofing dumpster', 'https://www.gaf.com/en-us/blog/residential-roofing/choosing-the-right-sized-roofing-dumpster-for-your-next-project-0864a7d8-6044-4834-b1f1-25231ef866c0')]
    bd, iko, gaf = dumpsters_src

    def lim(source, lo, hi, read, note=''):
        return {'source': source, 'tonsLo': lo, 'tonsHi': hi, 'readByUs': read, 'note': note}
    dumpsters = [
        {'yards': 10, 'valueLabel': 'Inferred', 'limits': [lim(bd, 1, 2, True), lim(iko, None, 2, True, 'chart says "less than two tons (4,000 lbs)"')]},
        {'yards': 20, 'valueLabel': 'Inferred', 'limits': [lim(bd, 2, 3, True), lim(iko, 3, 3, True, 'chart: three tons (6,000 lbs)'),
                                                          lim(gaf, 2, 3, False, 'search-result figure 4,000 to 6,000 lb; page not readable by us')]},
        {'yards': 30, 'valueLabel': 'Inferred', 'limits': [lim(bd, 2, 4, True), lim(gaf, 3, 4, False, 'search-result figure 6,000 to 8,000 lb')]},
        {'yards': 40, 'valueLabel': 'Inferred', 'limits': [lim(bd, 4, 5, True), lim(gaf, 4, 5, False, 'search-result figure 8,000 to 10,000 lb')]},
    ]
    for d in dumpsters:
        los = [x['tonsLo'] for x in d['limits'] if x['tonsLo'] is not None]
        his = [x['tonsHi'] for x in d['limits'] if x['tonsHi'] is not None]
        d['tonsTypical'] = [min(los) if los else None, max(his)]
        d['note'] = ('Included weight varies by hauler and county; many haulers refuse shingles in 30 and 40 yard bins. '
                     'Ask the Missoula-area hauler for its limit and overage rate.')

    doc = {
        'version': 1, 'generated_at': TODAY,
        'fallProtection': {
            'thresholdFt': 6,
            'rules': [
                rule('b13', '1926.501(b)(13)', 'Residential construction: protection at 6 feet or more',
                     'Each employee engaged in residential construction activities 6 feet (1.8 m) or more above lower levels shall be protected by '
                     'guardrail systems, safety net system, or personal fall arrest system unless another provision in paragraph (b) of this section '
                     'provides for an alternative fall protection measure.', '1926.501'),
                rule('steep', '1926.500(b)', 'Steep roof', 'Steep roof means a roof having a slope greater than 4 in 12 (vertical to horizontal).', '1926.500'),
                rule('low', '1926.500(b)', 'Low-slope roof', 'Low-slope roof means a roof having a slope less than or equal to 4 in 12 (vertical to horizontal).', '1926.500'),
                rule('k', '1926.502(k)', 'Fall protection plan',
                     'This option is available only to employees engaged in leading edge work, precast concrete erection work, or residential construction work '
                     '... who can demonstrate that it is infeasible or it creates a greater hazard to use conventional fall protection equipment. ... '
                     '(1) The fall protection plan shall be prepared by a qualified person and developed specifically for the site where the leading edge work, '
                     'precast concrete work, or residential construction work is being performed and the plan must be maintained up to date.', '1926.502'),
            ],
            'slope': {'lowSlopeMaxRiseIn12': 4, 'steepOverRiseIn12': 4},
            'setups': [
                {'id': 'low', 'label': 'Under 4/12', 'rise': {'lt': 4},
                 'setup': 'Standard personal fall arrest system (harness, lanyard, anchor) or a warning line system',
                 'valueLabel': SQ, 'note': "crew's own plan decides"},
                {'id': 'mid', 'label': '4/12 to 7/12', 'rise': {'gte': 4, 'lte': 7},
                 'setup': 'Personal fall arrest system plus roof brackets and toe boards',
                 'valueLabel': SQ, 'note': "crew's own plan decides"},
                {'id': 'steep', 'label': 'Over 7/12', 'rise': {'gt': 7},
                 'setup': 'Personal fall arrest system plus roof jacks and planks',
                 'valueLabel': SQ, 'note': "crew's own plan decides"},
            ],
            'riseRule': 'rise = pitch rise per 12 in of run; a setup matches when every listed test is true (lt <, lte <=, gte >=, gt >).',
            'setupNote': 'The setup table is an example grouping. OSHA itself calls exactly 4/12 low-slope (steep is over 4/12), so a roof at exactly 4/12 is in the '
                         'middle band here by choice. Any roof 6 ft or more above the lower level needs a system or a written plan.',
        },
        'crewDays': {
            'unit': 'squares per crew-day', 'crewSize': 4, 'valueLabel': SQ, 'note': 'replace with your own rates',
            'bands': [
                {'id': 'le6', 'label': '6/12 and under', 'riseMax': 6, 'tearOff': 30, 'install': 25},
                {'id': '7to9', 'label': '7/12 to 9/12', 'riseMin': 7, 'riseMax': 9, 'tearOff': 22, 'install': 18},
                {'id': 'ge10', 'label': '10/12 and over', 'riseMin': 10, 'tearOff': 15, 'install': 12}],
            'extraLayer': {'tearOffFactor': 1.5, 'installFactor': 1.0, 'valueLabel': SQ,
                           'note': 'replace with your own rates; each extra shingle layer makes tear-off take this many times longer'},
            'bandsRule': 'Round the pitch rise (per 12) up to a whole number, then take the band whose riseMin <= rise <= riseMax (missing riseMin = 0, missing riseMax = no limit).',
        },
        'tearOffWeights': {
            'unit': 'lb per square (100 sq ft)', 'note': 'Public sources disagree widely; weigh a real load at the scale and replace these.',
            'items': [
                {'id': 'asphalt-3tab', 'label': 'Asphalt 3-tab shingles',
                 **val(200, 'lb/sq', 'Inferred', src('IKO: dumpster size for roofing', 'https://www.iko.com/na/blog/dumpster-size-for-roofing/'),
                       'IKO: up to 190 lb per square plus about 10 lb of underlayment and nails. dumpsters.com says 230 to 250.', 150, 250)},
                {'id': 'asphalt-architectural', 'label': 'Asphalt architectural (laminate) shingles',
                 **val(300, 'lb/sq', 'Inferred', src('IKO and dumpsters.com shingle weight calculator', 'https://www.dumpsters.com/resources/shingle-weight-calculator'),
                       'IKO says under 230 plus 10 (about 240); dumpsters.com says 400 to 430. Value is a middle guess.', 230, 430)},
                {'id': 'wood-shake', 'label': 'Cedar wood shakes (dry)',
                 **val(350, 'lb/sq', 'Inferred', src('Chief Architect roofing material chart (search result, not read by us)',
                                                    'https://cloud-hd.chiefarchitect.com/1/images/design-articles/roofing-material/roofing-chart.pdf'),
                       'Sources range from about 150 to 550 lb per square depending on product and moisture. Weigh a sample.', 150, 550)},
                {'id': 'underlayment', 'label': 'Underlayment and nails (felt or synthetic)',
                 **val(10, 'lb/sq', 'Inferred', src('IKO: dumpster size for roofing', 'https://www.iko.com/na/blog/dumpster-size-for-roofing/'),
                       'IKO adds 10 lb per square for underlayment, nails and other debris.', 10, 20)}],
            'wetFactor': val(1.175, None, 'Inferred', src('dumpsters.com shingle weight calculator', 'https://www.dumpsters.com/resources/shingle-weight-calculator'),
                             'Rain-soaked shingles can weigh 15 to 20 percent more (search-result summary).', 1.15, 1.2),
        },
        'dumpsters': {'unit': 'tons included', 'note': 'Per-hauler included weight; overage is charged per ton.', 'sizes': dumpsters,
                      'sources': dumpsters_src},
        'ventilation': {
            'cite': 'IRC R806.2', 'valueLabel': 'Draft', 'status': 'to-confirm',
            'source': src('ICC IRC 2021, R806 roof ventilation', 'https://codes.iccsafe.org/content/IRC2021P2/chapter-8-roof-ceiling-construction'),
            'fetched_at': TODAY,
            'rule': 'Net free ventilating area not less than 1/150 of the area of the vented attic space.',
            'reducedRule': 'May be 1/300 where (1) a vapour retarder of 1 perm or less is installed on the warm side of the ceiling, or '
                           '(2) 40 to 50 percent of the required area is in upper vents at least 3 ft above the eave vents and the rest is at the eaves (balanced).',
            'ratio': {'standard': 150, 'reduced': 300},
            'formula': 'net free area (sq ft) = attic floor area (sq ft) / 150  (or / 300 when an exception applies); 1 sq ft = 144 sq in',
            'note': 'Model-code text written from memory of the code; the ICC site refused our fetch. Confirm with the local amendment.'},
        'pitchFactor': {
            'formula': 'slope factor = sqrt(1 + (rise/12)^2); sloped area = plan area x slope factor; rafter length = run x slope factor',
            'valueLabel': 'Measured', 'note': 'Pythagoras on a rise per 12 in of run.', 'table': pitch_factor_table()},
        'shingleWeather': {
            'maker': 'Owens Corning', 'product': 'Oakridge (and TruDefinition Oakridge)', 'status': 'confirmed', 'valueLabel': 'Measured',
            'coldWeatherBelowF': 40, 'coldWeatherBelowC': 4, 'fetched_at': TODAY,
            'quotes': [
                {'text': 'This bulletin provides recommendations for installation of Owens Corning asphalt shingles in cold weather when the air and surface '
                         'temperatures are at or below 40°F (4°C).', 'source': src('Owens Corning Technical Bulletin: Cold Weather Shingle Installation', OC_BULLETIN)},
                {'text': 'Direct exposure to the sun’s energy activates the sealant, allowing shingles to bond to the course below.',
                 'source': src('Owens Corning Technical Bulletin: Cold Weather Shingle Installation', OC_BULLETIN)},
                {'text': 'Shingles installed in cold weather may not immediately seal until warmer temperatures are present for the sealant to activate.',
                 'source': src('Owens Corning Technical Bulletin: Cold Weather Shingle Installation', OC_BULLETIN)},
                {'text': 'All shingles installed on the perimeter of the roof must be hand-sealed with four 1 inch dabs of ASTM D4586-compliant asphalt cement.',
                 'source': src('Owens Corning Oakridge and TruDefinition Oakridge installation instructions', OC_OAKRIDGE)},
                {'text': 'Handling: Use extra care in handling shingles when the temperature is below 40°F.',
                 'source': src('Owens Corning Oakridge and TruDefinition Oakridge installation instructions', OC_OAKRIDGE)}],
            'summary': 'At or below 40 F (air and surface) Owens Corning asks for extra care, a gap of no more than 1/16 in at end joints, and hand-sealing '
                       'the perimeter shingles. The sealant needs sun to bond, so cold-weather shingles may stay unsealed until it warms. '
                       'Owens Corning gives no single lowest sealing temperature; 40 F is its cold-weather line.',
            'note': 'Default shingle for the studio is Owens Corning Oakridge; check the instructions printed in the bundle for the product on the job.'},
        'credits': [
            {'name': 'eCFR, 29 CFR Part 1926 Subpart M (OSHA fall protection)', 'url': 'https://www.ecfr.gov/current/title-29/subtitle-B/chapter-XVII/part-1926/subpart-M', 'use': 'rule text'},
            {'name': 'Owens Corning Roofing, Oakridge installation instructions and TB cold weather bulletin', 'url': OC_OAKRIDGE, 'use': 'cold-weather rules'},
            {'name': 'IKO, Proper dumpster size for roofing and asphalt shingle disposal', 'url': 'https://www.iko.com/na/blog/dumpster-size-for-roofing/', 'use': 'weights, dumpster chart'},
            {'name': 'dumpsters.com, shingle weight calculator', 'url': 'https://www.dumpsters.com/resources/shingle-weight-calculator', 'use': 'weights'},
            {'name': 'Budget Dumpster, dumpster size pages', 'url': 'https://www.budgetdumpster.com/budget-dumpster-sizes/ten-yard-dumpster.php', 'use': 'weight limits'},
            {'name': 'GAF, choosing the right-sized roofing dumpster', 'url': 'https://www.gaf.com/en-us/blog/residential-roofing/choosing-the-right-sized-roofing-dumpster-for-your-next-project-0864a7d8-6044-4834-b1f1-25231ef866c0', 'use': 'weight limits (search result)'},
            {'name': 'International Code Council, IRC 2021 R806', 'url': 'https://codes.iccsafe.org/content/IRC2021P2/chapter-8-roof-ceiling-construction', 'use': 'attic ventilation (model code)'}],
    }
    return doc


def build(site=None):
    doc = build_doc()
    path = os.path.join(out_dir(site), 'safety.json')
    return path, write_json(path, doc), doc


def fetch():
    os.makedirs(CACHE, exist_ok=True)
    for name, url in FETCH_URLS.items():
        req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Encoding': 'gzip'})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
            if r.headers.get('Content-Encoding') == 'gzip':
                import gzip
                data = gzip.decompress(data)
        with open(os.path.join(CACHE, name), 'wb') as f:
            f.write(data)
        print('got', name, len(data))


if __name__ == '__main__':
    if '--fetch' in sys.argv:
        fetch()
    else:
        p, size, _ = build(next((a for a in sys.argv[1:] if not a.startswith('-')), None))
        print(p, size // 1024 or 1, 'KB')
