#!/usr/bin/env python3
"""Polite fetcher for the yards lane: robots.txt checked per host, per-host delay (>=1 s, or the site's
Crawl-delay), on-disk cache under raw/, no retries on 403/429 (no bot-wall workaround)."""
import gzip, hashlib, json, os, sys, time, urllib.parse, urllib.request, urllib.robotparser, ssl
UA = "RooftecCatalogBot/1.0 (public product pages only; robots.txt obeyed)"
HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "..", "raw")
os.makedirs(RAW, exist_ok=True)
_robots, _last = {}, {}
CTX = ssl.create_default_context(cafile="/root/.ccr/ca-bundle.crt") if os.path.exists("/root/.ccr/ca-bundle.crt") else None

def _rp(host, scheme):
    if host not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            req = urllib.request.Request(f"{scheme}://{host}/robots.txt", headers={"User-Agent": UA})
            txt = urllib.request.urlopen(req, timeout=25, context=CTX).read().decode("utf-8", "replace")
            rp.parse(txt.splitlines())
        except Exception:
            rp.parse([])
        _robots[host] = rp
        _last[host] = time.time()
    return _robots[host]

def allowed(url):
    u = urllib.parse.urlparse(url)
    return _rp(u.netloc, u.scheme).can_fetch(UA, url) and _rp(u.netloc, u.scheme).can_fetch("*", url)

def fetch(url, force=False, maxbytes=3_000_000, cache=True):
    """Return (status, text). Cached by URL hash. Raises PermissionError when robots disallows."""
    u = urllib.parse.urlparse(url)
    key = hashlib.sha1(url.encode()).hexdigest()[:16]
    path = os.path.join(RAW, f"{u.netloc}_{key}.html.gz")
    if cache and os.path.exists(path) and not force:
        return 200, gzip.open(path, "rt", encoding="utf-8").read()
    rp = _rp(u.netloc, u.scheme)
    if not (rp.can_fetch(UA, url) and rp.can_fetch("*", url)):
        raise PermissionError(f"robots.txt disallows {url}")
    delay = max(1.2, float(rp.crawl_delay("*") or 0), float(rp.crawl_delay(UA) or 0))
    wait = _last.get(u.netloc, 0) + delay - time.time()
    if wait > 0: time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml"})
    try:
        r = urllib.request.urlopen(req, timeout=30, context=CTX)
        body = r.read(maxbytes).decode("utf-8", "replace"); status = r.status
    except urllib.error.HTTPError as e:
        body, status = "", e.code
    except Exception as e:
        body, status = "", 0
    _last[u.netloc] = time.time()
    if status == 200 and cache:
        gzip.open(path, "wt", encoding="utf-8", compresslevel=9).write(body)
    return status, body

if __name__ == "__main__":
    for a in sys.argv[1:]:
        s, b = fetch(a); print(a, s, len(b))

def fetched_at(url):
    """UTC time the cached copy of url was fetched (file mtime), else now."""
    import datetime
    u = urllib.parse.urlparse(url)
    p = os.path.join(RAW, f"{u.netloc}_{hashlib.sha1(url.encode()).hexdigest()[:16]}.html.gz")
    t = os.path.getmtime(p) if os.path.exists(p) else time.time()
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
