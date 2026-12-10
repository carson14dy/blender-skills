"""Studio kinds used by the Sioux Falls catalog lane.

EXISTING kinds are the ones handoffs/studio-lab/site/js/materials-taxonomy.js already lists (file is read-only for this lane).
PROPOSED kinds fill the types that have kinds: [] there, plus new types for products the studio has no type for
(skylights, soffit/fascia, tools, plastic panels). Nothing here edits materials-taxonomy.js.
Each entry: kind -> (project, type, label, status, slot-or-None, blurb)
"""
EX, NEW = 'existing', 'proposed'
# (project, type, label, status, layer/slot, blurb)
KINDS = {
 # --- roof coverings (existing)
 'architectural': ('roof', 'architectural', 'Architectural shingle', EX, 'covering', ''),
 'threeTab': ('roof', 'threeTab', '3-tab shingle', EX, 'covering', ''),
 'panel': ('roof', 'ribbed', 'Ribbed metal panel', EX, 'covering', ''),
 'proRib': ('roof', 'ribbed', 'Pro-Rib panel', EX, 'covering', ''),
 'corrugated': ('roof', 'corrugated', 'Corrugated panel', EX, 'covering', ''),
 'standingSeam': ('roof', 'standingSeam', 'Standing seam', EX, 'covering', ''),
 'proSnap': ('roof', 'standingSeam', 'Pro-Snap', EX, 'covering', ''),
 'stoneCoated': ('roof', 'stoneCoated', 'Stone-coated steel', EX, 'covering', ''),
 'cedar': ('roof', 'cedar', 'Cedar shake', EX, 'covering', ''),
 'undercourse': ('roof', 'cedar', 'Undercourse', EX, 'covering', ''),
 # --- roll roofing (type exists, kinds: [])
 'rollMineral': ('roof', 'rollRoofing', 'Mineral-surface / granular cap roll', NEW, None, 'Granule-surfaced cap sheets and mineral roll roofing (SBS, APP, fiberglass).'),
 'rollSmooth': ('roof', 'rollRoofing', 'Smooth modified-bitumen roll', NEW, None, 'Smooth-surface modified bitumen and smooth roll roofing.'),
 'rollMembrane': ('roof', 'rollRoofing', 'Single-ply membrane roll', NEW, None, 'EPDM and other single-ply rubber/synthetic membrane.'),
 # --- tile and slate (type exists, kinds: []): no product on either supplier list
 'tile': ('roof', 'tileSlate', 'Roof tile', NEW, None, 'Clay or concrete tile. No Home Depot #4301 product found.'),
 'slate': ('roof', 'tileSlate', 'Natural or synthetic slate', NEW, None, 'No Home Depot #4301 product found.'),
 # --- new type: plastic panels
 'plasticPanel': ('roof', 'plasticPanels', 'Plastic / polycarbonate roof panel', NEW, None, 'Translucent corrugated polycarbonate, PVC and fiberglass panels for porches, greenhouses and sheds.'),
 # --- accessories (existing)
 'shingleCap': ('accessories', 'hipRidge', 'Hip & ridge shingle', EX, 'ridgeCap', ''),
 'metalCap': ('accessories', 'metalCap', 'Metal ridge cap', EX, 'ridgeCap', ''),
 'starter': ('accessories', 'starter', 'Starter shingle', EX, 'starter', ''),
 'dripEdge': ('accessories', 'dripEdge', 'Drip edge', EX, 'dripEdge', ''),
 'rakeTrim': ('accessories', 'dripEdge', 'Rake trim', EX, 'dripEdge', ''),
 'valley': ('accessories', 'valley', 'Valley flashing', EX, 'valley', ''),
 'ridgeVent': ('accessories', 'ridgeVent', 'Ridge vent', EX, 'ridgeVent', ''),
 'closure': ('accessories', 'ridgeVent', 'Closure strip', EX, 'ridgeVent', ''),
 # --- flashing (type exists, kinds: [])
 'stepFlashing': ('accessories', 'flashing', 'Step flashing', NEW, None, 'Pre-bent step flashing and preformed shingle flashing.'),
 'pipeFlashing': ('accessories', 'flashing', 'Pipe boot / vent pipe flashing', NEW, None, 'Pipe boots, vent pipe and service-mast flashing.'),
 'chimneyFlashing': ('accessories', 'flashing', 'Chimney flashing kit', NEW, None, 'Chimney and curb flashing kits.'),
 'rollFlashing': ('accessories', 'flashing', 'Roll flashing', NEW, None, 'Flat roll and sheet flashing (not valley).'),
 'wallFlashing': ('accessories', 'flashing', 'Wall / apron / Z flashing', NEW, None, 'Apron, endwall/sidewall, Z-bar, window cap and ledger flashing.'),
 'kickoutFlashing': ('accessories', 'flashing', 'Kickout flashing', NEW, None, 'Roof-to-wall kickout diverters.'),
 # --- roof vents (type exists, kinds: [])
 'staticVent': ('accessories', 'roofVents', 'Static / box / louver vent', NEW, None, 'Box, slant-back, louver and round static roof vents.'),
 'turbineVent': ('accessories', 'roofVents', 'Turbine vent', NEW, None, 'Wind turbine (whirlybird) vents and turbine heads.'),
 'powerVent': ('accessories', 'roofVents', 'Powered / solar attic fan', NEW, None, 'Powered and solar attic and exhaust fans.'),
 'soffitVent': ('accessories', 'roofVents', 'Soffit vent', NEW, None, 'Under-eave and continuous soffit vents.'),
 # --- nails (type exists, kinds: [])
 'roofingNail': ('accessories', 'nails', 'Roofing nail', NEW, None, 'Coil and hand-drive roofing nails.'),
 'roofScrew': ('accessories', 'nails', 'Roofing screw / fastener', NEW, None, 'Metal-roof screws with washers, wood fasteners, snow-guard fasteners.'),
 # --- sealants (type exists, kinds: [])
 'roofCement': ('accessories', 'sealants', 'Roof cement / patch', NEW, None, 'Plastic roof cement, flashing cement, wet patch.'),
 'roofCoating': ('accessories', 'sealants', 'Roof coating', NEW, None, 'Elastomeric, acrylic, asphalt and silicone roof coatings.'),
 'roofSealant': ('accessories', 'sealants', 'Roof sealant / caulk', NEW, None, 'Roof sealers, lap sealant, caulk.'),
 'roofAdhesive': ('accessories', 'sealants', 'Roofing adhesive / primer', NEW, None, 'Bonding adhesives and primers.'),
 'roofFabric': ('accessories', 'sealants', 'Reinforcing fabric', NEW, None, 'Glass or polyester repair fabric used with cement and coatings.'),
 'gutterSealant': ('accessories', 'sealants', 'Gutter sealant', NEW, None, 'Gutter and seam sealants and solvents.'),
 # --- underlayment (existing)
 'synthetic': ('underlayment', 'synthetic', 'Synthetic underlayment', EX, 'underlayment', ''),
 'felt': ('underlayment', 'felt', 'Felt', EX, 'underlayment', ''),
 'baseSheet': ('underlayment', 'felt', 'Base sheet', EX, 'underlayment', ''),
 'iceWater': ('underlayment', 'iceWater', 'Ice & water shield', EX, 'iceWater', ''),
 'flashingTape': ('underlayment', 'flashingTape', 'Flashing / seam tape', EX, None, ''),
 # --- gutters
 'gutterApron': ('gutters', 'gutterApron', 'Gutter apron', EX, 'dripEdge', ''),
 'gutter': ('gutters', 'gutterSystems', 'Gutter', NEW, None, 'Gutter runs, K-style and half-round, and gutter combo kits.'),
 'downspout': ('gutters', 'gutterSystems', 'Downspout & extension', NEW, None, 'Downspouts, extensions and flexible drain pipe.'),
 'gutterFitting': ('gutters', 'gutterSystems', 'Gutter fitting', NEW, None, 'End caps, miters, outlets, elbows, connectors, seamers.'),
 'gutterHardware': ('gutters', 'gutterSystems', 'Gutter hardware', NEW, None, 'Hangers, brackets, spikes, bands, ferrules, screws, rivets.'),
 'splashBlock': ('gutters', 'gutterSystems', 'Splash block', NEW, None, 'Splash blocks and downspout diverters.'),
 'gutterGuard': ('gutters', 'gutterGuards', 'Gutter guard / strainer', NEW, None, 'Gutter covers, screens, micro-mesh, foam and downspout strainers.'),
 # --- products with no type in the studio today (proposed new types)
 'fixedSkylight': ('skylights', 'skylightUnits', 'Fixed skylight', NEW, None, 'Fixed deck- and curb-mount skylights.'),
 'ventedSkylight': ('skylights', 'skylightUnits', 'Vented / egress skylight', NEW, None, 'Manual and solar venting skylights and roof windows.'),
 'solarTube': ('skylights', 'solarTubes', 'Solar tube / tubular skylight', NEW, None, 'Sun tunnels and tubular skylight kits.'),
 'skylightFlashing': ('skylights', 'skylightParts', 'Skylight flashing kit', NEW, None, 'Deck- and curb-mount flashing kits.'),
 'skylightAccessory': ('skylights', 'skylightParts', 'Skylight accessory', NEW, None, 'Domes, diffusers, tubes, blinds, controls, replacement parts.'),
 'soffit': ('trim', 'soffit', 'Soffit', NEW, None, 'Vented and solid soffit panels and soffit channels.'),
 'fascia': ('trim', 'fascia', 'Fascia', NEW, None, 'Fascia boards and wraps.'),
 'roofTool': ('tools', 'roofTools', 'Roofing tool / safety gear', NEW, None, 'Roof tools, safety equipment, jacks, brackets, snow guards.'),
 'gutterTool': ('tools', 'roofTools', 'Gutter tool', NEW, None, 'Gutter cleaning and installation tools.'),
 # --- the studio's own fallback (accessories > Other): off-topic marketplace listings
 'unidentified': ('accessories', 'other', 'Unidentified (name not captured)', NEW, None, 'Menards snapshot rows whose product name did not come through.'),
 'nonRoofItem': ('accessories', 'other', 'Not a roofing material', NEW, None, 'Listed under a roofing category but not roofing material (flagged for review).'),
}
PROPOSED_TYPES = {
 'plasticPanels': dict(project='roof', label='Plastic & polycarbonate panels', blurb='Translucent corrugated panels for porches, greenhouses and sheds.', slot=None),
 'skylightUnits': dict(project='skylights', label='Skylights', blurb='Fixed and venting deck- and curb-mount skylights.', slot=None),
 'solarTubes': dict(project='skylights', label='Solar tubes', blurb='Tubular skylights and sun tunnels.', slot=None),
 'skylightParts': dict(project='skylights', label='Skylight flashing & parts', blurb='Flashing kits, domes, tubes, blinds.', slot=None),
 'soffit': dict(project='trim', label='Soffit', blurb='Vented and solid soffit.', slot=None),
 'fascia': dict(project='trim', label='Fascia', blurb='Fascia boards and wraps.', slot=None),
 'roofTools': dict(project='tools', label='Roofing & gutter tools', blurb='Tools, roof safety gear and snow guards.', slot=None),
}
PROPOSED_PROJECTS = {
 'skylights': dict(label='Skylights', blurb='Skylights, solar tubes and flashing kits'),
 'trim': dict(label='Soffit & fascia', blurb='Soffit, fascia and trim'),
 'tools': dict(label='Tools & safety', blurb='Roofing and gutter tools, fall protection'),
}
