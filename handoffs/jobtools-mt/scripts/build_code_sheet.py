#!/usr/bin/env python3
"""Step 1. Code sheet by area -> catalog/jobtools/code-sheet.json  (no network needed).

Run: python3 -I scripts/build_code_sheet.py [SITE_DIR]

Status rule: "confirmed" ONLY when the builder's author read the official page text directly.
Everything else is "to-confirm" (best public source named) or "owner-entry" (ASCE 7 values the owner pastes).
Value labels used here: Measured = read from the official page; Draft = official source, not read by us / not
stated in words; Inferred = third-party or search-result evidence only.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from jt_common import fact, src, check_fact, write_json, out_dir  # noqa: E402

TODAY = os.environ.get('JT_TODAY', '2026-12-09')

ASCE = src('ASCE 7 Hazard Tool (free, read on screen)', 'https://ascehazardtool.org/')
ICC_IRC9 = src('ICC IRC 2021, chapter 9 roof assemblies', 'https://codes.iccsafe.org/content/IRC2021P2/chapter-9-roof-assemblies')
DLI_CODES = src('Montana DLI Building Codes Program', 'https://bsd.dli.mt.gov/building-codes-permits/')
DLI_SNOW = src('Montana DLI: Snow Load Information', 'https://bsd.dli.mt.gov/Building-Codes-Permits/snow-load-information')
DLI_STATE_PERMIT = src('Montana DLI: is a state building permit needed',
                       'https://bsd.dli.mt.gov/building-codes-permits/permit-applications/building-permits/state-building-permit')
ARM154 = src('ARM 24.301.154 (state adopts the IRC)',
             'https://regulations.justia.com/states/montana/department-24/chapter-24-301/subchapter-24-301-1/rule-24-301-154')
CCL = src('Montana Construction Contractor License (CCL) Program', 'https://boards.bsd.dli.mt.gov/construction-contractor/')

ICC_NOTE = 'Model-code text; the ICC site refused our fetch. Check local amendments.'

CREDITS = [
    {'name': 'Montana Department of Labor & Industry, Building Codes Program', 'url': 'https://bsd.dli.mt.gov/building-codes-permits/',
     'use': 'state code notice, state permit rule, office'},
    {'name': 'Montana DLI Construction Contractor License Program', 'url': 'https://boards.bsd.dli.mt.gov/construction-contractor/',
     'use': 'contractor licence page'},
    {'name': 'Missoula County Public Works, Building Permits & Inspections',
     'url': 'https://www.missoulacounty.gov/departments/public-works/building-permits-inspections/', 'use': 'county building division'},
    {'name': 'City of Missoula', 'url': 'https://www.missoula.gov/3652/Development', 'use': 'city permit pages'},
    {'name': 'City of Helena, Building Division', 'url': 'https://helenamt.gov/Business/Building-Code', 'use': 'code requirements page'},
    {'name': 'City of Kalispell', 'url': 'https://www.kalispell.com/268/permits', 'use': 'building department'},
    {'name': 'City of Bozeman, Community Development', 'url': 'https://www.bozemanmt.gov/departments/community-development/building', 'use': 'building division'},
    {'name': 'City of Sioux Falls, Building Services',
     'url': 'https://www.siouxfalls.gov/business-permits/permits-licenses-inspections/permits/building-permits', 'use': 'permit FAQ'},
    {'name': 'ASCE 7 Hazard Tool', 'url': 'https://ascehazardtool.org/', 'use': 'ground snow load and wind speed (owner entry)'},
    {'name': 'International Code Council, IRC 2021', 'url': 'https://codes.iccsafe.org/content/IRC2021P2/chapter-9-roof-assemblies',
     'use': 'R905, R908 roof rules (model code)'},
    {'name': 'Administrative Rules of Montana (via Justia)', 'url': 'https://regulations.justia.com/states/montana/department-24/chapter-24-301/subchapter-24-301-1/rule-24-301-154',
     'use': 'ARM 24.301.154'},
]


def model_code_facts():
    """Roof rules from the model IRC; same text for every area, local amendments may differ."""
    return [
        fact('underlayment', 'Underlayment under asphalt shingles',
             'Underlayment required (R905.1.1). Slopes 2:12 to under 4:12 need double underlayment; no asphalt shingles below 2:12 (R905.2.2).',
             'to-confirm', 'Draft', ICC_IRC9, TODAY, ICC_NOTE),
        fact('drip_edge', 'Drip edge', 'Drip edge at eaves and rakes (R905.2.8.5): under the underlayment at eaves, over it at rakes.',
             'to-confirm', 'Draft', ICC_IRC9, TODAY, ICC_NOTE),
        fact('max_layers', 'Max shingle layers', 2, 'to-confirm', 'Draft', ICC_IRC9, TODAY,
             'IRC R908.3.1.1: no re-cover when the roof already has two applications; tear off to the deck. ' + ICC_NOTE, unit='layers'),
    ]


def asce_facts():
    why = 'Owner pastes this once per area from the ASCE 7 Hazard Tool; the site cannot call it.'
    return [
        fact('ground_snow_load', 'Ground snow load (pg)', None, 'owner-entry', 'Draft', ASCE, TODAY, why, unit='psf'),
        fact('design_wind_speed', 'Design wind speed (Risk Category II)', None, 'owner-entry', 'Draft', ASCE, TODAY, why, unit='mph'),
    ]


def mt_common(office_fact, reroof_fact, ice_fact, irc_note_extra=''):
    return [
        fact('irc_edition', 'IRC edition adopted',
             '2021 IRC until 26 Sep 2026; the state says the 2024 codes take effect 26 Sep 2026',
             'to-confirm', 'Draft', ARM154, TODAY,
             'ARM 24.301.154 had the 2021 IRC; the state banner (next fact) names 2024 codes from 26 Sep 2026. Ask the office which edition applies. ' + irc_note_extra),
        fact('state_code_notice', 'State code notice (read on the state page)',
             'The 2024 codes are taking effect on the following September 26, 2026', 'confirmed', 'Measured', DLI_CODES, TODAY,
             'Banner on the state page, read directly; it does not name the IRC edition.'),
        ice_fact,
        fact('min_roof_snow_load', 'Minimum roof snow load', 30, 'confirmed', 'Measured', DLI_SNOW, TODAY,
             'State page read directly: "the minimum design roof snow load after allowed reductions shall be 30 psf"; the building official determines '
             'the load, and outside certified jurisdictions the ASCE 7 Hazard Tool is used. Use the ASCE 7 value when it is higher.', unit='psf'),
        *asce_facts(),
        reroof_fact,
        office_fact,
        *model_code_facts(),
        fact('contractor_licence', 'Contractor licence (Montana)', 'Montana Construction Contractor License (CCL) Program, Dept. of Labor & Industry',
             'confirmed', 'Measured', CCL, TODAY,
             'Page title read: a licence, not registration. Start date not read; check its FAQ before the first job.'),
    ]


def build_areas():
    areas = []

    # --- City of Missoula
    areas.append({
        'id': 'missoula-city', 'name': 'City of Missoula', 'state': 'MT',
        'match': {'city': 'Missoula', 'county': 'Missoula', 'countyFips': '30063', 'state': 'MT'},
        'facts': mt_common(
            fact('permit_office', 'Permit office', 'City of Missoula, Development Services: building permits (online permit portal)',
                 'to-confirm', 'Draft', src('City of Missoula: Development', 'https://www.missoula.gov/3652/Development'), TODAY,
                 'The Development page lists Permits, Residential Construction and an online permit portal; city main line 406-552-6000. '
                 'The building-division pages returned 503 when we tried, so the office name is not confirmed.'),
            fact('reroof_permit', 'Re-roof needs a permit?', 'yes', 'to-confirm', 'Inferred',
                 src('City of Missoula news item: roofing permits through the online portal', 'https://www.missoula.gov/3652/Development'), TODAY,
                 'Third-party permit guides and a city news item about a roof-permit guide say yes; no official page stating the rule was readable. '
                 'An address outside the city limits falls under the county instead.'),
            fact('ice_barrier', 'Ice barrier required?', 'to-confirm', 'to-confirm', 'Draft', ICC_IRC9, TODAY,
                 'No official Missoula page found. IRC R905.1.2 requires one where there is a history of ice forming along the eaves; '
                 'Missoula winters make that likely. Ask on the first permit.')),
    })

    # --- Missoula County, outside city limits
    areas.append({
        'id': 'missoula-county', 'name': 'Missoula County (outside city limits)', 'state': 'MT',
        'match': {'county': 'Missoula', 'countyFips': '30063', 'state': 'MT', 'outsideCity': True},
        'facts': mt_common(
            fact('permit_office', 'Permit office', 'Missoula County Public Works, Building Division', 'confirmed', 'Measured',
                 src('Missoula County: Building Permits & Inspections', 'https://www.missoulacounty.gov/departments/public-works/building-permits-inspections/'),
                 TODAY,
                 'Page read: the Building Division ensures the safety of structures within Missoula County but outside city limits; '
                 'permit intake 406-258-3701 (option 1).'),
            fact('reroof_permit', 'Re-roof needs a permit?', 'yes', 'to-confirm', 'Draft',
                 src('Missoula County: Building Permits & Inspections', 'https://www.missoulacounty.gov/departments/public-works/building-permits-inspections/'),
                 TODAY,
                 'The page offers "Schedule remote roof inspection", so roof work is inspected, but it does not state the permit rule in words.'),
            fact('ice_barrier', 'Ice barrier required?', 'to-confirm', 'to-confirm', 'Draft', ICC_IRC9, TODAY,
                 'The county page has a "Snow and Wind" section; no ice-barrier rule is stated there.'))
        + [fact('county_design_gust', 'County stated design wind gust (3-second)', 105, 'confirmed', 'Measured',
                src('Missoula County: Building Permits & Inspections', 'https://www.missoulacounty.gov/departments/public-works/building-permits-inspections/'),
                TODAY,
                'Page read directly: "Structures built within Missoula County must be able to withstand wind gusts of up to 105 mph for a three-second duration." '
                'A check on the ASCE 7 value the owner pastes (design_wind_speed); the page also says snow load differs across the county, '
                'found by latitude and longitude on the county GIS map.', unit='mph')],
    })

    # --- Helena / Lewis and Clark County
    helena_src = src('City of Helena: Codes & Design Requirements', 'https://helenamt.gov/Business/Building-Code')
    areas.append({
        'id': 'helena-lewis-clark', 'name': 'Helena / Lewis and Clark County', 'state': 'MT',
        'match': {'city': 'Helena', 'county': 'Lewis and Clark', 'countyFips': '30049', 'state': 'MT'},
        'facts': mt_common(
            fact('permit_office', 'Permit office', 'City of Helena, Building Division (City-County Building)', 'to-confirm', 'Draft',
                 src('City of Helena: Permit Types', 'https://www.helenamt.gov/Departments/Community-Development/Building/Building-Permitting-Applications/Permit-Types'),
                 TODAY,
                 'Phone 406-447-8438 per the city page (read by a fetch helper, our own fetch got 403). '
                 'Outside Helena the county site refused our fetch (403); the county office is not confirmed.'),
            fact('reroof_permit', 'Re-roof needs a permit?', 'yes', 'to-confirm', 'Draft',
                 src('City of Helena: Permit Types', 'https://www.helenamt.gov/Departments/Community-Development/Building/Building-Permitting-Applications/Permit-Types'),
                 TODAY,
                 'The page has a "Roofing Repair or Replacement" section with a Re-Roofing Application; it does not say "required" in words.'),
            fact('ice_barrier', 'Ice barrier required?', 'yes', 'to-confirm', 'Draft', helena_src, TODAY,
                 'City page lists "Ice and Water Barrier Under-layment Required: Yes" (read by a fetch helper and by the screens lane; our own scripted fetch gets 403, '
                 'and we do not work around that, so it is not marked confirmed). '
                 'The same page lists snow load 30 psf minimum and wind 106 mph (3-second); use ASCE 7 for the site.'),
            irc_note_extra='The Helena page lists the 2024 IRC; it is inconsistent about its dates, so the city edition is not settled.'),
    })

    # --- Kalispell / Flathead County
    areas.append({
        'id': 'kalispell-flathead', 'name': 'Kalispell / Flathead County', 'state': 'MT',
        'match': {'city': 'Kalispell', 'county': 'Flathead', 'countyFips': '30029', 'state': 'MT'},
        'facts': mt_common(
            fact('permit_office', 'Permit office', 'City of Kalispell Building Department (city and its jurisdiction); outside it, the state Building Codes Program',
                 'to-confirm', 'Draft', src('City of Kalispell: Permits', 'https://www.kalispell.com/268/permits'), TODAY,
                 'Kalispell page read by a fetch helper: permits are processed by the Building Department, 406-758-7730. '
                 'Flathead County says it runs no county building department (search result of flathead.mt.gov; page was down when tried), '
                 'so unincorporated work falls to the state program: 406-841-2056.'),
            fact('reroof_permit', 'Re-roof needs a permit?', 'yes', 'to-confirm', 'Inferred', src('City of Kalispell: Permits', 'https://www.kalispell.com/268/permits'),
                 TODAY,
                 'Third-party guides say yes inside Kalispell; no official statement found. State law exempts residential buildings under five dwelling units '
                 'from a STATE permit outside certified cities (state page), so unincorporated county re-roofs may need no permit.'),
            fact('ice_barrier', 'Ice barrier required?', 'to-confirm', 'to-confirm', 'Draft', ICC_IRC9, TODAY,
                 'No official Kalispell or Flathead page read. Ask on the first permit.')),
    })

    # --- Bozeman / Gallatin County
    boz = src('City of Bozeman: reroof handout and design criteria', 'https://www.bozemanmt.gov/departments/community-development/building/bozeman-design-criteria')
    areas.append({
        'id': 'bozeman-gallatin', 'name': 'Bozeman / Gallatin County', 'state': 'MT',
        'match': {'city': 'Bozeman', 'county': 'Gallatin', 'countyFips': '30031', 'state': 'MT'},
        'facts': mt_common(
            fact('permit_office', 'Permit office', 'City of Bozeman, Community Development: Building Division', 'to-confirm', 'Draft',
                 src('City of Bozeman: Building', 'https://www.bozemanmt.gov/departments/community-development/building'), TODAY,
                 'Phone 406-582-2375 from a search result of the city handout; the city site returned 403 to our fetch. '
                 'Gallatin County: the pages read cover zoning only (406-582-3130); who permits outside Bozeman is not confirmed.'),
            fact('reroof_permit', 'Re-roof needs a permit?', 'yes', 'to-confirm', 'Draft', boz, TODAY,
                 'Search result of the city handout: permits are required for roofing/reroofing of one- and two-family dwellings and townhouses, '
                 'with a dry-in inspection before shingles go on. Page not readable from here (403).'),
            fact('ice_barrier', 'Ice barrier required?', 'yes', 'to-confirm', 'Draft', boz, TODAY,
                 'The city design-criteria page cites IRC R905.1.2 (search result). Page not readable from here (403).')),
    })

    # --- Sioux Falls SD (comparison)
    sf = src('City of Sioux Falls: Building Permit FAQs',
             'https://www.siouxfalls.gov/business-permits/permits-licenses-inspections/permits/building-permits/building-permit-faqs')
    areas.append({
        'id': 'sioux-falls', 'name': 'City of Sioux Falls, SD (old home base)', 'state': 'SD',
        'match': {'city': 'Sioux Falls', 'county': 'Minnehaha', 'countyFips': '46099', 'state': 'SD'},
        'facts': [
            fact('irc_edition', 'IRC edition adopted', '2021 IRC', 'to-confirm', 'Inferred', sf, TODAY,
                 'The FAQ page does not state the edition. Comparison only.'),
            fact('ice_barrier', 'Ice barrier required?', 'to-confirm', 'to-confirm', 'Draft', ICC_IRC9, TODAY, 'Not stated on the pages read.'),
            fact('min_roof_snow_load', 'Minimum roof snow load', None, 'owner-entry', 'Draft', ASCE, TODAY,
                 'South Dakota has no 30 psf state minimum we know of; use the ASCE 7 value for the site.', unit='psf'),
            *asce_facts(),
            fact('reroof_permit', 'Re-roof needs a permit?', 'yes', 'to-confirm', 'Draft', sf, TODAY,
                 'FAQ (read by a fetch helper) lists "Re-shingle and re-side" under projects for which a permit is required.'),
            fact('permit_office', 'Permit office', 'City of Sioux Falls, Building Services', 'to-confirm', 'Draft',
                 src('City of Sioux Falls: Building Permits', 'https://www.siouxfalls.gov/business-permits/permits-licenses-inspections/permits/building-permits'),
                 TODAY, 'Phone 605-367-8670 per the FAQ. The city site refuses scripted fetches (403), so we did not read it ourselves.'),
            *model_code_facts(),
            fact('contractor_licence', 'Contractor licence (Sioux Falls)', 'Residential Roofing & Repair Contractor license (City of Sioux Falls)',
                 'to-confirm', 'Inferred',
                 src('City of Sioux Falls: Residential Roofing & Repair Contractor',
                     'https://www.siouxfalls.gov/business-permits/permits-licenses-inspections/licensing/contractor-licensing/roof-repair-contractor'),
                 TODAY, 'Search-result title and summary only; the city does not reciprocate licences from other states.'),
        ],
    })
    return areas


def build(site=None):
    areas = build_areas()
    doc = {'version': 1, 'generated_at': TODAY, 'areas': areas, 'credits': CREDITS,
           'labels': {'Measured': 'read directly from the official page', 'Draft': 'official source named, not read word for word by us',
                      'Inferred': 'third-party or search-result evidence only', 'Illustrative': 'example value'}}
    problems = validate(doc)
    path = os.path.join(out_dir(site), 'code-sheet.json')
    size = write_json(path, doc)
    return path, size, problems


def validate(doc):
    problems = []
    for a in doc['areas']:
        keys = set()
        for f in a['facts']:
            problems += check_fact(f, a['id'] + ': ')
            keys.add(f['key'])
        for need in ('irc_edition', 'ice_barrier', 'min_roof_snow_load', 'ground_snow_load', 'design_wind_speed',
                     'reroof_permit', 'permit_office', 'underlayment', 'drip_edge', 'max_layers', 'contractor_licence'):
            if need not in keys:
                problems.append(f'{a["id"]}: missing fact {need}')
    return problems


if __name__ == '__main__':
    p, size, problems = build(sys.argv[1] if len(sys.argv) > 1 else None)
    print(p, size // 1024 or 1, 'KB;', len(problems), 'warnings')
    for x in problems:
        print('WARN', x)
