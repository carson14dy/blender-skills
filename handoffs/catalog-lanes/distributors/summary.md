# Distributors lane (L3): what each supplier carries

Captured 2026-12-10 from public pages only. 2671 product rows, all with `price: null` and priceNote "Quote: price from the branch". Pricing status for every supplier stays "private". Types with `*` are proposed new types; proposed kinds are listed in `mapping.json`.

| Supplier | Products | Studio types covered (rows) |
|---|---|---|
| MacArthur Co. – Missoula | 2263 | flashing 565, hipRidge 357, architectural 333, dripEdge 325, nails 169, roofVents 107, lowSlope* 66, valley 62, iceWater 55, starter 51, ridgeVent 44, synthetic 32, roofInsulation* 30, sealants 21, felt 15, compositeRoofing* 15, tileSlate 7, threeTab 6, other 3 |
| SRS Building Products – Missoula | 80 | other 13, flashing 10, architectural 10, roofVents 8, sealants 6, metalRoofing* 6, skylights* 5, cedar 5, lowSlope* 4, synthetic 4, roofInsulation* 2, nails 2, compositeRoofing* 1, stoneCoated 1, tileSlate 1, iceWater 1, soffitFascia* 1 |
| ABC Supply Co. – Missoula | 179 | metalRoofing* 21, iceWater 20, gutterSystems 18, synthetic 17, flashing 16, sealants 13, roofInsulation* 12, roofVents 11, tileSlate 11, skylights* 10, soffitFascia* 7, architectural 7, nails 6, compositeRoofing* 6, cedar 4 |
| ABC Supply Co. – Kalispell | 179 | metalRoofing* 21, iceWater 20, gutterSystems 18, synthetic 17, flashing 16, sealants 13, roofInsulation* 12, roofVents 11, tileSlate 11, skylights* 10, soffitFascia* 7, architectural 7, nails 6, compositeRoofing* 6, cedar 4 |
| MaCon Supply – Missoula | 30 | lowSlope* 6, sealants 6, skylights* 3, roofInsulation* 3, architectural 3, metalRoofing* 2, nails 2, other 1, flashing 1, synthetic 1, stoneCoated 1, compositeRoofing* 1 |
| Builders FirstSource – Missoula | 8 | architectural 1, metalRoofing* 1, roofVents 1, felt 1, iceWater 1, synthetic 1, dripEdge 1, flashing 1 |
| Builders FirstSource – Butte Lumber Yard | 8 | architectural 1, metalRoofing* 1, roofVents 1, felt 1, iceWater 1, synthetic 1, dripEdge 1, flashing 1 |
| Northwest Drywall & Roofing Supply – Kalispell | 25 | architectural 5, roofVents 4, metalRoofing* 3, compositeRoofing* 3, cedar 2, lowSlope* 2, stoneCoated 1, roofInsulation* 1, synthetic 1, felt 1, iceWater 1, soffitFascia* 1 |
| MaCon Supply – Helena | 30 | lowSlope* 6, sealants 6, skylights* 3, roofInsulation* 3, architectural 3, metalRoofing* 2, nails 2, other 1, flashing 1, synthetic 1, stoneCoated 1, compositeRoofing* 1 |
| Northwest Drywall & Roofing Supply – Helena | 25 | architectural 5, roofVents 4, metalRoofing* 3, compositeRoofing* 3, cedar 2, lowSlope* 2, stoneCoated 1, roofInsulation* 1, synthetic 1, felt 1, iceWater 1, soffitFascia* 1 |
| Builders FirstSource – Kalispell Lumber Yard | 8 | architectural 1, metalRoofing* 1, roofVents 1, felt 1, iceWater 1, synthetic 1, dripEdge 1, flashing 1 |
| Convoy Supply – Helena | 86 | lowSlope* 23, roofVents 14, synthetic 11, skylights* 8, metalRoofing* 7, sealants 7, architectural 5, compositeRoofing* 5, nails 3, flashing 2, cedar 1 |
| Builders FirstSource – Helena (East Helena) Lumber Yard | 8 | architectural 1, metalRoofing* 1, roofVents 1, felt 1, iceWater 1, synthetic 1, dripEdge 1, flashing 1 |
| MaCon Supply – Kalispell | 30 | lowSlope* 6, sealants 6, skylights* 3, roofInsulation* 3, architectural 3, metalRoofing* 2, nails 2, other 1, flashing 1, synthetic 1, stoneCoated 1, compositeRoofing* 1 |

## Per supplier

### MacArthur Co. – Missoula (`macarthur-co-missoula`)
MacArthur Co.: public online catalogue with item-level names (shingles by line and colour, hip and ridge, starter, underlayment, vents, flashing, drip edge, nails). Company-wide, no branch stock; items are not buyable online and show no prices. Metal roofing panels and gutters are not in the residential list. Hand tools, fall protection and pallets were skipped; commercial roofing is summarised per sub-category.
- Brands: 44; named lines: none. Rows by kind: shingleCap 357, flashing 351, architectural 333, dripEdge 325, pipeFlashing 137, roofVent 107, fastener 94, stepFlashing 77, roofingNail 75, valley 62, lowSlopeMembrane 60, iceWater 55, starter 51, ridgeVent 44.
- Not published: prices (all), stock counts, colour lists beyond what the item name shows (colour parsed from the name, best effort), spec sheets, branch carry list.

### SRS Building Products – Missoula (`srs-building-products-missoula`)
SRS: the Missoula branch page lists categories carried (asphalt shingles, cedar shakes, metal roofing, skylights, gutter materials, ventilation, coatings and waterproofing, commercial roofing, insulation). Brand list = SRS "Key Suppliers" page tagged by category, company-wide ("each branch's inventory varies"); exclusive brand TopShield (underlayment, ice and water, vents, nails, coatings). No lines or colours; pricing and orders sit behind the Roof Hub login. Accessory brands that are not clearly one product type are left out of products (listed in srs.json).
- Brands: 79; named lines: TopShield / TopShield PRO / CraftGrade. Rows by kind: unsorted 13, flashing 10, asphaltShingle 10, roofVent 8, sealant 6, metalRoofing 6, skylight 5, cedar 5, lowSlopeMembrane 4, underlaymentOther 4, roofInsulation 2, compositeShingle 1, stoneCoated 1, roofTile 1.
- Not published: prices (all), stock counts, colour lists for most lines, spec sheets, branch carry list.

### ABC Supply Co. – Missoula (`abc-supply-missoula`)
ABC Supply: company product pages list manufacturer "partners" per category (asphalt, metal, composite, cedar, tile, slate, underlayment, ice and water, vents, fasteners, cements, metal accessories, gutters, skylights, insulation). Pages say partners are "not available at all locations" and point to a Location Finder that is script-rendered (nothing to capture without running its app). No lines, colours, profiles or spec sheets are published.
- Brands: 126; named lines: none. Rows by kind: metalRoofing 21, iceWater 20, gutter 18, underlaymentOther 17, flashing 16, sealant 13, roofInsulation 12, roofVent 11, skylight 10, soffitFascia 7, asphaltShingle 7, fastener 6, compositeShingle 6, roofTile 6.
- Not published: prices (all), stock counts, colour lists for most lines, spec sheets, branch carry list.

### ABC Supply Co. – Kalispell (`abc-supply-kalispell`)
Same company catalogue as Missoula; Kalispell branch page (#1285) has no product list.
- Brands: 126; named lines: none. Rows by kind: metalRoofing 21, iceWater 20, gutter 18, underlaymentOther 17, flashing 16, sealant 13, roofInsulation 12, roofVent 11, skylight 10, soffitFascia 7, asphaltShingle 7, fastener 6, compositeShingle 6, roofTile 6.
- Not published: prices (all), stock counts, colour lists for most lines, spec sheets, branch carry list.

### MaCon Supply – Missoula (`macon-supply-missoula`)
MaCon Supply: concrete and construction supplier; the company Products page has a "Commercial Roofing" group (metal roofing, shingles, single-ply, skylights, coatings, sheet metal...) and a Manufacturers page (Atlas Roofing, DECRA, DaVinci, Fabral, GAF, Malarkey, Mule-Hide, Duro-Last, Genflex...). Branch pages show concrete items only. Product type per brand is editorial. Low confidence for residential roofing.
- Brands: 19; named lines: none. Rows by kind: sealant 6, lowSlopeMembrane 5, skylight 3, roofInsulation 3, asphaltShingle 3, metalRoofing 2, fastener 2, unsorted 1, flashing 1, drain 1, underlaymentOther 1, stoneCoated 1, compositeShingle 1.
- Not published: prices (all), stock counts, colour lists for most lines, spec sheets, branch carry list.

### Builders FirstSource – Missoula (`builders-firstsource-missoula`)
Builders FirstSource: the company roofing page names only categories (asphalt, metal, ventilation, felt/ice-and-water/synthetic underlayment, drip edge/flashing) and says products vary by location. No brands, lines or colours. The Butte, East Helena and Kalispell branch pages do NOT list roofing among their products; Missoula has no branch page on bldr.com. Treat as low-confidence carry.
- Brands: 0; named lines: none. Rows by kind: asphaltShingle 1, metalRoofing 1, roofVent 1, felt 1, iceWater 1, synthetic 1, dripEdge 1, flashing 1.
- Not published: prices (all), stock counts, colour lists for most lines, spec sheets, branch carry list.

### Builders FirstSource – Butte Lumber Yard (`bfs-butte`)
As Missoula; Butte branch page lists lumber, trusses, wall panels, doors, millwork, windows, not roofing.
- Brands: 0; named lines: none. Rows by kind: asphaltShingle 1, metalRoofing 1, roofVent 1, felt 1, iceWater 1, synthetic 1, dripEdge 1, flashing 1.
- Not published: prices (all), stock counts, colour lists for most lines, spec sheets, branch carry list.

### Northwest Drywall & Roofing Supply – Kalispell (`nw-drywall-roofing-kalispell`)
Same page as Helena.
- Brands: 21; named lines: DensDeck roof board, Duration series (link target), Flintastic (self-adhered), Gorilla Guard EverFelt 30 (link target), Lion Guard ice and water, MetalWorks (Aston Wood steel shingle linked), Presidio, Symphony, soffit (link target). Rows by kind: asphaltShingle 4, roofVent 4, metalRoofing 3, compositeShingle 3, cedar 2, lowSlopeMembrane 2, stoneCoated 1, architectural 1, roofInsulation 1, synthetic 1, felt 1, iceWater 1, soffitFascia 1.
- Not published: prices (all), stock counts, colour lists for most lines, spec sheets, branch carry list.

### MaCon Supply – Helena (`macon-supply-helena`)
As Missoula.
- Brands: 19; named lines: none. Rows by kind: sealant 6, lowSlopeMembrane 5, skylight 3, roofInsulation 3, asphaltShingle 3, metalRoofing 2, fastener 2, unsorted 1, flashing 1, drain 1, underlaymentOther 1, stoneCoated 1, compositeShingle 1.
- Not published: prices (all), stock counts, colour lists for most lines, spec sheets, branch carry list.

### Northwest Drywall & Roofing Supply – Helena (`nw-drywall-roofing-helena`)
Northwest Drywall and Roofing Supply: one roofing page for all four stores with named lines where it links them (TAMKO MetalWorks, CertainTeed Presidio and Symphony, Owens Corning Duration, Atlas Gorilla Guard EverFelt 30, Lion Guard ice and water), brands for asphalt (CertainTeed limited availability, GAF, TAMKO, Malarkey, OC), DECRA, DaVinci, Boral, cedar, vents. No colours or prices.
- Brands: 21; named lines: DensDeck roof board, Duration series (link target), Flintastic (self-adhered), Gorilla Guard EverFelt 30 (link target), Lion Guard ice and water, MetalWorks (Aston Wood steel shingle linked), Presidio, Symphony, soffit (link target). Rows by kind: asphaltShingle 4, roofVent 4, metalRoofing 3, compositeShingle 3, cedar 2, lowSlopeMembrane 2, stoneCoated 1, architectural 1, roofInsulation 1, synthetic 1, felt 1, iceWater 1, soffitFascia 1.
- Not published: prices (all), stock counts, colour lists for most lines, spec sheets, branch carry list.

### Builders FirstSource – Kalispell Lumber Yard (`bfs-kalispell`)
As Missoula; Kalispell branch page lists lumber, doors, millwork, windows, mill shop, not roofing.
- Brands: 0; named lines: none. Rows by kind: asphaltShingle 1, metalRoofing 1, roofVent 1, felt 1, iceWater 1, synthetic 1, dripEdge 1, flashing 1.
- Not published: prices (all), stock counts, colour lists for most lines, spec sheets, branch carry list.

### Convoy Supply – Helena (`convoy-supply-helena`)
Convoy Supply: brand logos by category (asphalt, metal, cedar, composite, flashing, skylights, underlayment, drains, fasteners, caulk, ventilation, low-slope). Shared with Convoy Canada (several .ca links). "Some manufacturers may not be available at all locations". The branch location-detail pages are disallowed by robots.txt, so branch stock was not read. No lines or colours.
- Brands: 67; named lines: none. Rows by kind: lowSlopeMembrane 18, roofVent 14, underlaymentOther 11, skylight 8, metalRoofing 7, sealant 7, asphaltShingle 5, compositeShingle 5, drain 5, fastener 3, flashing 2, cedar 1.
- Not published: prices (all), stock counts, colour lists for most lines, spec sheets, branch carry list.

### Builders FirstSource – Helena (East Helena) Lumber Yard (`bfs-east-helena`)
As Missoula; East Helena branch page lists lumber, doors, millwork, windows, not roofing.
- Brands: 0; named lines: none. Rows by kind: asphaltShingle 1, metalRoofing 1, roofVent 1, felt 1, iceWater 1, synthetic 1, dripEdge 1, flashing 1.
- Not published: prices (all), stock counts, colour lists for most lines, spec sheets, branch carry list.

### MaCon Supply – Kalispell (`macon-supply-kalispell`)
As Missoula.
- Brands: 19; named lines: none. Rows by kind: sealant 6, lowSlopeMembrane 5, skylight 3, roofInsulation 3, asphaltShingle 3, metalRoofing 2, fastener 2, unsorted 1, flashing 1, drain 1, underlaymentOther 1, stoneCoated 1, compositeShingle 1.
- Not published: prices (all), stock counts, colour lists for most lines, spec sheets, branch carry list.

## Proposed new kinds

| kind | proposed type | rows |
|---|---|---|
| asphaltShingle | architectural | 30 |
| metalRoofing | metalRoofing* | 40 |
| compositeShingle | compositeRoofing* | 31 |
| roofTile | tileSlate | 10 |
| slateRoof | tileSlate | 5 |
| lowSlopeMembrane | lowSlope* | 89 |
| stepFlashing | flashing | 77 |
| pipeFlashing | flashing | 137 |
| flashing | flashing | 381 |
| roofVent | roofVents | 145 |
| roofingNail | nails | 76 |
| fastener | nails | 106 |
| sealant | sealants | 53 |
| skylight | skylights* | 26 |
| gutter | gutterSystems | 18 |
| soffitFascia | soffitFascia* | 9 |
| roofInsulation | roofInsulation* | 48 |
| slipSheet | felt | 3 |
| tileAccessory | tileSlate | 4 |
| underlaymentOther | synthetic | 33 |
| drain | lowSlope* | 12 |
| unsorted | other | 17 |

## Method and limits

- Public pages only, robots.txt read per host, plain GET, no login, no forms, no quote requests, no bot-wall workaround, nothing from a manufacturer site (distributor pages name no lines or colours that a manufacturer page could be cited for without implying branch stock).
- MacArthur Co. catalogue pages were paged through (about 190 list pages, 1.2 s apart); only the item names and URLs are kept.
- **Crawl-delay incident (ABC Supply):** abcsupply.com robots.txt has `Crawl-delay: 10` above its `User-agent: *` group. The first version of `scripts/fetch.py` ignored that orphan line, so 21 ABC pages were fetched 1-2 s apart instead of 10 s. Fixed in `fetch.py` (it now honours a Crawl-delay anywhere in the file); no more ABC requests were made. No block or error resulted. `check.py` prints a WARN for it.
- Brand-to-kind for SRS and MaCon is editorial (what the manufacturer mainly makes), marked `kindBasis` on those rows. MacArthur brand and colour are parsed from item names and are best effort (brand null when not recognised).
- Not covered: ABC Location Finder branch brands (script-rendered), SRS Roof Hub and ABC myABCsupply (logins), Convoy branch detail pages (robots disallow), manufacturer colour lists (not cited).
