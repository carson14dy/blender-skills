#!/usr/bin/env python3 -I
"""Convoy product pages -> parsed/convoy.json: {page: {category: [{brand, site}]}} from the logo blocks."""
import gzip,re,json,os,html,urllib.parse
HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.join(HERE,'..')
log=[json.loads(l) for l in open(os.path.join(ROOT,'raw/fetch-log.jsonl'))]
out={}
for r in log:
    if 'convoy-supply.com/our-products' not in r['url'] or r.get('status')!=200: continue
    s=gzip.open(os.path.join(ROOT,r['path']),'rt',errors='replace').read()
    s=re.sub(r'<style[^>]*>.*?</style>','',s,flags=re.S)
    cats={}; cur=None
    for m in re.finditer(r'data-placeholder-label="([^"]*)"|<h2>([^<]*)</h2>|<img[^>]*title=[\'"]([^\'"]*)[\'"][^>]*>\s*</div>\s*<a href=[\'"]([^\'"]*)[\'"] class="logo-link"',s):
        if m.group(1): cur=html.unescape(m.group(1)).replace('&amp;','&')
        elif m.group(2): 
            if m.group(2).strip() not in ('Get in Touch','We Deliver'): cur=html.unescape(m.group(2)).strip()
        else:
            cats.setdefault(cur,[]).append({'logoTitle':m.group(3),'site':urllib.parse.urlparse(m.group(4)).netloc.replace('www.','')})
    out[r['url']]={'fetched_at':r['fetched_at'],'categories':cats}
os.makedirs(os.path.join(ROOT,'parsed'),exist_ok=True)
json.dump(out,open(os.path.join(ROOT,'parsed/convoy.json'),'w'),indent=1)
for u,v in out.items():
    print(u)
    for c,l in v['categories'].items(): print('  ',c,':',', '.join(x['site'] for x in l))
