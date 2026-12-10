#!/usr/bin/env python3 -I
"""Polite fetcher: robots.txt checked per host, >=1 s between requests (per-host Crawl-delay honoured), plain GET, no workarounds.
usage: fetch.py URL [URL...]  -> saves raw/<host>/<hash>.html, prints status + path. Stops on 401/403/429/bot wall (no retry)."""
import sys, os, re, gzip, time, hashlib, urllib.request, urllib.robotparser, urllib.parse, json, datetime
UA = "Mozilla/5.0 (compatible; rooftec-catalog-research/1.0)"
HERE = os.path.dirname(os.path.abspath(__file__)); RAW = os.path.join(HERE, "..", "raw")
_rp = {}; _last = {}
def robots(host):
    if host not in _rp:
        rp = urllib.robotparser.RobotFileParser(); rp.set_url(f"https://{host}/robots.txt")
        try:
            r = urllib.request.urlopen(urllib.request.Request(f"https://{host}/robots.txt", headers={"User-Agent": UA}), timeout=20)
            txt = r.read().decode("utf-8", "replace"); rp.parse(txt.splitlines())
            rp._cd = max([float(x) for x in re.findall(r"(?im)^\s*crawl-delay:\s*([0-9.]+)", txt)] or [0])  # orphan Crawl-delay lines count too
        except urllib.error.HTTPError as e:
            if e.code in (401, 403): rp.disallow_all = True   # honour: robots gated
            else: rp.allow_all = True
        except Exception: rp.allow_all = True
        _rp[host] = rp
    return _rp[host]
def get(url):
    u = urllib.parse.urlparse(url); host = u.netloc
    rp = robots(host)
    if not rp.can_fetch("*", url): return {"url": url, "status": "robots-disallow"}
    delay = max(1.2, float(rp.crawl_delay("*") or 0), getattr(rp, "_cd", 0))
    w = _last.get(host, 0) + delay - time.time()
    if w > 0: time.sleep(w)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r: body = r.read(); st = r.status; fin = r.geturl()
    except urllib.error.HTTPError as e: body = e.read(); st = e.code; fin = url
    except Exception as e: _last[host] = time.time(); return {"url": url, "status": "error", "error": str(e)[:200]}
    _last[host] = time.time()
    d = os.path.join(RAW, host); os.makedirs(d, exist_ok=True)
    p = os.path.join(d, hashlib.sha1(url.encode()).hexdigest()[:12] + ".html.gz")
    gzip.open(p, "wb").write(body)
    return {"url": url, "final": fin, "status": st, "bytes": len(body), "path": os.path.relpath(p, os.path.join(HERE, "..")), "fetched_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
if __name__ == "__main__":
    log = os.path.join(HERE, "..", "raw", "fetch-log.jsonl")
    for url in sys.argv[1:]:
        r = get(url); print(json.dumps(r)); open(log, "a").write(json.dumps(r) + "\n")
        if r["status"] in (401, 403, 429): print("STOP: gated", file=sys.stderr); break
