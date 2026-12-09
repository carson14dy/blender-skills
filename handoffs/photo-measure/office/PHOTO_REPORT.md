# Photo measurements: Rooftec office

Photo evidence for the 2238 42nd St office, set against the desk estimate (2019 3-ft DSM + state footprint). Every photo reading is a rectified-plane or camera-match value with a Monte-Carlo 1-sigma; the desk's own 1-sigma is shown beside it. `inside` = within the desk's own +-1 sigma, `outside` = beyond it, `CONFLICT` = |difference| over 3 combined sigma.

## Photos

0 public photo(s) of this building were found and measured; 1 entries in the manifest.
- `owner-streetview-2025-08`: owner-supplied screenshot of Google Street View imagery, 2025-08, licence: Google imagery, all rights reserved; owner-supplied, used for internal measurement only, not redistributed (awaiting the coordinator: the image has not been given to this lane; picks template ready in office/picks/)

## Where the search came up empty

- Zillow home page for the address: blocked: PerimeterX captcha page (HTTP 403). Left alone.
- Trulia home page for the address: blocked: PerimeterX captcha page (HTTP 403). Left alone.
- Homes.com property page for the address: blocked: Access Denied (HTTP 403). Left alone.
- Realtor.com detail page for the address: blocked: HTTP 429 interstitial. Left alone.
- Redfin home page and street index: blocked: HTTP 202 / 302 challenge, no content. A web search shows Redfin's street index lists the address with no photos. Left alone.
- Web search for the exact address on listing and brokerage sites: no listing page for this address found. Results were other houses on the street (one sold listing and two active ones across the street); none is this building, so none was read.
- Mapillary (graph.mapillary.com images by bounding box): needs a client token: 'Invalid OAuth 2.0 Access Token' (code 190). A free Mapillary client token as a network secret for graph.mapillary.com unblocks it. Not requested by this lane.
- KartaView (api.openstreetcam.org 2.0 photo list): TLS certificate is for another host name (wildcard of apolloservice.openstreetcam.org); the old kartaview.org/1.0 list endpoint answers 404. Not bypassed: no verification switched off, no alternate host guessed.
- Montana Cadastral API (svc.mt.gov/msl/cadastralapi swagger): no photo, image or sketch field in any endpoint. Fields the measure lane already reads (year built, stories, roof, additions) are unchanged; no owner fields were read.

## Measurements against the desk estimate

No photo has been measured yet. See `README.md` ("How to measure the coordinator's screenshot"): the picks file for it is `office/picks/streetview_front_elevation.TEMPLATE.json`.

## Joint camera solve of the three owner screenshots

Photos B (garage gable) and C (eave side) solved together against the desk model with its own numbers free (`pm_photo.py solve`, `photomeasure/bundle.py`). Photo A has one usable point and teaches nothing. Each value is the median over the assumption sets whose fit is sound (chi2 per residual up to 1.5); sigma = within-run bootstrap and spread between the runs, in quadrature. Single-run bootstrap sigmas are optimistic when a solution sits against a prior or a pitch limit, so they are not used alone.

| Quantity | Joint value | Range over runs | Desk | Diff | z | Result |
|---|---|---|---|---|---|---|
| garage | 4.57/12 +- 0.60/12 | 4.08/12 to 4.71/12 | 3.68/12 +- 0.30/12 | +0.89 | +1.3 | outside |
| main | 3.49/12 +- 0.40/12 | 3.49/12 to 3.53/12 | 3.82/12 +- 0.30/12 | -0.33 | -0.7 | outside |
| apex_fraction | 0.395 +- 0.051 | 0.340 to 0.466 | 0.605 +- 0.060 | -0.21 | -2.7 | outside |
| garage_ridge_ft | 16.65 ft +- 1.64 ft | 14.89 ft to 17.23 ft | 14.38 ft +- 0.98 ft | +2.27 | +1.2 | outside |
| main_ridge_ft | 15.04 ft +- 1.78 ft | 14.96 ft to 15.05 ft | 15.12 ft +- 0.98 ft | -0.07 | -0.0 | inside |
| front_eave_ft | 10.68 ft +- 1.77 ft | 10.55 ft to 10.69 ft | 10.34 ft +- 0.98 ft | +0.34 | +0.2 | inside |

Runs averaged: 5 (freetilt-level-eaves+symmetric-gable level-eaves+symmetric-gable, prior x3, chi2 55/52, freetilt-level-eaves level-eaves, prior x3, chi2 46/51, freetilt-none no extra assumption, prior x3, chi2 44/50, freetilt-symmetric-gable symmetric-gable, prior x3, chi2 48/51, freetilt-x1 no extra assumption, prior x1, chi2 60/50).

Runs **not** averaged, because the picks do not fit their constraint set (chi2 per residual over 1.5): coordinator-x10-none (no extra assumption, chi2 110 for 62 residuals, camera pitch -1/-3 deg, priors pulled past 2 sigma: drop -2.7, ro +3.2, C.y +2.2, C.theta -2.9, C.rho +6.8); coordinator-x3-equal-doors (equal-doors, chi2 133 for 63 residuals, camera pitch -1/-3 deg, priors pulled past 2 sigma: drop -2.7, ro +3.3, C.y +2.2, C.theta -2.8, C.rho +6.9); coordinator-x3-level-eaves (level-eaves, chi2 124 for 63 residuals, camera pitch -1/-3 deg, priors pulled past 2 sigma: drop -2.7, ro +3.3, C.y +2.2, C.theta -2.8, C.rho +6.9); coordinator-x3-none (no extra assumption, chi2 124 for 62 residuals, camera pitch -1/-3 deg, priors pulled past 2 sigma: drop -2.7, ro +3.3, C.y +2.2, C.theta -2.8, C.rho +6.9); coordinator-x3-symmetric-gable (symmetric-gable, chi2 133 for 63 residuals, camera pitch -1/-3 deg, priors pulled past 2 sigma: drop -2.7, ro +3.3, C.y +2.2, C.theta -2.8, C.rho +6.9); freetilt-pitch0 (no extra assumption, chi2 80 for 50 residuals, camera pitch -1/-1 deg, priors pulled past 2 sigma: drop -2.1, ro +3.4, B.z -2.7, C.rho +3.1, C.lnf +2.1).
Reading: forcing both cameras level (pitch and roll 0 +- 1 degree) with one focal length and a shared street level needs a roll of about 7 degrees on photo C and puts the front eave at 5 ft or lower; the picks and the 'level camera' assumption cannot both hold. With the tilt left free both cameras sit about 12 degrees pitched down.
