# Price panel test run (2026-12-09)

Full harness `run_all.js` (all parts, artifact CSP server, headless Chromium), result files `errors`:
tabs [], suppliers desktop/phone light/phone dark [], prices desktop/phone light/phone dark [], lab [], lab-wasm [], phone light/dark [], dark [],
webgpu ['[pageerror] Instance dropped in popErrorScope'] (software SwiftShader WebGPU adapter; identical on the untouched base site, see references/testing.md).
`serve.py` printed 0 `UNSERVED` lines. `node --test scripts/test/prices.test.mjs`: 6 of 6 pass.
`prices` part: 47 supplier cards, 0 blank (10 public panels, 24 "Quote only, call when you have a job", 13 "Prices not online"); Home Depot Missoula panel 19 lines / 42 rows, 0 $/sq mismatches recomputed from the numbers on screen; estimate for 25 sq, 10% waste, 300 sq ft ice and water = $3,916.02; 0 requests to other sites while the panels ran; no horizontal scroll at 390 px light and dark.
