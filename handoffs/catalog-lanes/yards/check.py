#!/usr/bin/env python3
"""Validator for the yards lane. Exit 0 = pass. Also rebuilds into memory and requires products.json to match (fresh-run test)."""
import json, os, re, subprocess, sys, tempfile, shutil
Y = os.path.dirname(os.path.abspath(__file__)); err = []
def bad(m): err.append(m)
P = json.load(open(f"{Y}/products.json")); M = json.load(open(f"{Y}/mapping.json"))
sup = {s["slug"] for s in json.load(open(f"{Y}/../../suppliers-mt/suppliers.json"))["suppliers"]}
sys.path.insert(0, f"{Y}/scripts"); import build_products as B
ids = set(); lane = set(B.LANE)
MAKER = re.compile(r"epicsteelcorp|glaciersteel|protechsteel|gaf\.com|owenscorning|certainteed|fabral|metalsales|malarkey|pabco|tamko")
for s in B.LANE:
    if s not in sup: bad(f"lane slug {s} not in suppliers.json")
    if not any(s in p["carriedBy"] for p in P["products"]): bad(f"supplier {s} has no products")
for p in P["products"]:
    i = p["id"]
    if i in ids: bad(f"dup id {i}")
    ids.add(i)
    for f in ("kind", "type", "name", "url", "source", "fetched_at", "carriedBy", "prices"):
        if not p.get(f): bad(f"{i}: missing {f}")
    if p["kind"] not in M["kinds"]: bad(f"{i}: kind {p['kind']} not in mapping.json")
    elif M["kinds"][p["kind"]]["type"] != p["type"]: bad(f"{i}: type mismatch")
    if not re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d", p["fetched_at"] or ""): bad(f"{i}: fetched_at format")
    if not str(p["url"]).startswith("https://"): bad(f"{i}: url not https")
    if set(p["prices"]) != set(p["carriedBy"]): bad(f"{i}: prices keys != carriedBy")
    for s in p["carriedBy"]:
        if s not in lane: bad(f"{i}: carriedBy {s} outside lane")
        e = p["prices"].get(s, {})
        for f in ("price", "priceNote", "unit", "availability", "url", "fetched_at"):
            if f not in e: bad(f"{i}/{s}: price entry lacks {f}")
        if e.get("price") is None:
            if not str(e.get("priceNote", "")).startswith("Quote: price from the store"): bad(f"{i}/{s}: null price without Quote note")
        else:
            if not (isinstance(e["price"], (int, float)) and e["price"] > 0): bad(f"{i}/{s}: bad price")
            if "murdochs.com" not in e["url"]: bad(f"{i}/{s}: price from non-supplier-retail url {e['url']}")
            if MAKER.search(e["url"]): bad(f"{i}/{s}: price cited from manufacturer site")
            if not s.startswith("murdochs-"): bad(f"{i}/{s}: unexpected price outside Murdoch's")
    if p["type"] != M["kinds"].get(p["kind"], {}).get("type"): pass
    blob = json.dumps(p)
    if re.search(r"[\w.]+@[\w.]+\.[a-z]{2,}|\(\d{3}\)\s?\d{3}-\d{4}", blob): bad(f"{i}: email/phone in row")
if len({v for p in P["products"] for v in p["carriedBy"] if v.startswith("murdochs-")}) != 7: bad("Murdoch's: not all 7 stores present")
mur = [p for p in P["products"] if "murdochs-missoula" in p["carriedBy"]]
if not any(p["prices"]["murdochs-missoula"]["price"] for p in mur): bad("Murdoch's has no priced product")
for p in mur:
    if len({json.dumps(p["prices"][s]) for s in p["carriedBy"]}) != 1: bad(f"{p['id']}: Murdoch's stores disagree")
for k, v in M["kinds"].items():
    if v["status"] not in ("existing", "proposed"): bad(f"mapping {k} status")
raw = sum(os.path.getsize(os.path.join(a, f)) for a, _, fs in os.walk(f"{Y}/raw") for f in fs) if os.path.isdir(f"{Y}/raw") else 0
if raw > 5_000_000: bad(f"raw captures {raw} bytes > 5 MB")
tot = sum(os.path.getsize(os.path.join(a, f)) for a, _, fs in os.walk(Y) for f in fs if "__pycache__" not in a)
if tot > 12_000_000: bad(f"lane folder {tot} bytes is large")
# fresh run: rebuild from data/ into a temp dir and compare byte for byte
tmp = tempfile.mkdtemp()
r = subprocess.run([sys.executable, f"{Y}/scripts/build_products.py", tmp], capture_output=True, text=True)
if r.returncode: bad("fresh rebuild failed: " + r.stderr[-300:])
else:
    for f in ("products.json", "mapping.json", "summary.md"):
        if open(f"{tmp}/{f}").read() != open(f"{Y}/{f}").read(): bad(f"{f} differs from a fresh rebuild")
shutil.rmtree(tmp, ignore_errors=True)
print(f"{len(P['products'])} products, raw {raw} B")
if err: print("FAIL\n" + "\n".join(err[:60])); sys.exit(1)
print("OK")
