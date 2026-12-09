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
