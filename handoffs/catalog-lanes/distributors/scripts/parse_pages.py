#!/usr/bin/env python3 -I
"""Parse the brand-list pages of ABC Supply, NW Drywall & Roofing, MaCon Supply and the BFS roofing/branch pages from raw/ into parsed/*.json."""
import gzip,re,json,os,html,glob,urllib.parse
HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.join(HERE,'..')
log=[json.loads(l) for l in open(os.path.join(ROOT,'raw/fetch-log.jsonl'))]
def page(url):
    r=[x for x in log if x['url']==url and x.get('status')==200]
    if not r: return None,None
    r=r[-1]; return gzip.open(os.path.join(ROOT,r['path']),'rt',errors='replace').read(),r
def clean(s): return html.unescape(re.sub(r'\s+',' ',re.sub(r'<[^>]+>',' ',s))).strip()
os.makedirs(os.path.join(ROOT,'parsed'),exist_ok=True)

# ---- ABC: "<Category> Partners" list
abc={}
for u in sorted({x['url'] for x in log if 'abcsupply.com/products/' in x['url'] and x.get('status')==200}):
    s,r=page(u)
    s=re.sub(r'<(script|style)[^>]*>.*?</\1>','',s,flags=re.S)
    m=re.search(r'<h\d[^>]*>\s*([^<]*Partners)\s*</h\d>(.*?)(?=The manufacturers listed above|Order on the go)',s,flags=re.S)
    if not m: continue
    brands=[clean(x) for x in re.findall(r'<li[^>]*>(.*?)</li>',m.group(2),flags=re.S)] or [clean(x) for x in re.split(r'<br ?/?>|</p>|</div>',m.group(2)) if clean(x)]
    intro=re.search(r'ABC Supply is a wholesale distributor of[^<]*',s)
    abc[u]={'category':html.unescape(m.group(1)).replace(' Partners','').strip(),'brands':[b for b in brands if b],'fetched_at':r['fetched_at'],'intro':intro.group(0).strip() if intro else None}
json.dump(abc,open(os.path.join(ROOT,'parsed/abc.json'),'w'),indent=1)

# ---- NW Drywall roofing sections
s,r=page('https://nw-drywall.com/roofing-products/')
nw={'url':r['url'],'fetched_at':r['fetched_at'],'sections':{}}
for m in re.finditer(r'<h2[^>]*>([^<]*)</h2>(.*?)(?=<h2|<div class="social-icons|$)',s,flags=re.S):
    name=clean(m.group(1)); ents=[]
    for p in re.findall(r'<p>(.*?)</p>',m.group(2),flags=re.S):
        for part in re.split(r'<br ?/?>',p):
            a=re.search(r'<a [^>]*href="([^"]*)"[^>]*>(.*?)</a>',part,flags=re.S); label=clean(part)
            ents.append({'name':clean(a.group(2)) if a else label,'note':clean(re.sub(r'<a .*?</a>','',part,flags=re.S)) or None,'link':a.group(1) if a else None})
    if ents: nw['sections'][name]=ents
json.dump(nw,open(os.path.join(ROOT,'parsed/nw-drywall.json'),'w'),indent=1)

# ---- MaCon products page + manufacturers + commercial roofing category
s,r=page('https://www.maconsupply.net/products')
t=[x for x in clean(re.sub(r'</(div|p|li|h\d|span|a)>','\n',s)).split('\n')]
txt=html.unescape(re.sub(r'<[^>]+>','\n',re.sub(r'<(script|style)[^>]*>.*?</\1>','',s,flags=re.S)))
lines=[l.strip() for l in txt.split('\n') if l.strip()]
i=lines.index('Commercial Roofing'); j=lines.index('Construction Production')
mc={'products_url':r['url'],'fetched_at':r['fetched_at'],'commercialRoofing':lines[i+1:j]}
s2,r2=page('https://www.maconsupply.net/manufacturers')
mc['manufacturers']=sorted({urllib.parse.urlparse(h).netloc.replace('www.','') for h in re.findall(r'href="(https?://[^"]*)"',s2) if not re.search(r'maconsupply|google|facebook|yelp|thryv|instagram|linkedin|youtube|cdn-website|goo\.gl',h)})
mc['manufacturers_url']=r2['url']; mc['manufacturers_fetched_at']=r2['fetched_at']
json.dump(mc,open(os.path.join(ROOT,'parsed/macon.json'),'w'),indent=1)

# ---- BFS roofing page + branch product statements
bfs={'sections':{}, 'branches':{}}
s,r=page('https://www.bldr.com/products/roofing')
for name in ['ASPHALT','METAL','VENTILATION','UNDERLAYMENTS','FLASHING/TRIM']:
    m=re.search(name.replace('/','\\/')+r'\s*</[^>]+>\s*(?:<[^>]+>\s*)*<p[^>]*>(.*?)</p>',s,flags=re.S) or re.search(r'>\s*'+name.replace('/','\\/')+r'\s*<.*?<p[^>]*>(.*?)</p>',s,flags=re.S)
    bfs['sections'][name]=clean(m.group(1)) if m else None
bfs['url']=r['url']; bfs['fetched_at']=r['fetched_at']
for slug,u in {'bfs-butte':'https://www.bldr.com/location/butte-mt-lumber-yard/BUTEMTYD','bfs-east-helena':'https://www.bldr.com/location/helena-mt-lumber-yard/HLNAMTYD','bfs-kalispell':'https://www.bldr.com/location/kalispell-mt-lumber-yard/KALIMTYD'}.items():
    s,r=page(u); m=re.search(r'offers the following building products and solutions:\s*([^<]*)',s)
    bfs['branches'][slug]={'url':u,'fetched_at':r['fetched_at'],'offers':[x.strip().rstrip('.') for x in html.unescape(m.group(1)).split(',')] if m else None}
json.dump(bfs,open(os.path.join(ROOT,'parsed/bfs.json'),'w'),indent=1)
print(json.dumps({'abc':{k.split('/products/')[1]:len(v['brands']) for k,v in abc.items()},'nw':{k:len(v) for k,v in nw['sections'].items()},'macon':len(mc['commercialRoofing']),'bfs':bfs},indent=1)[:2500])
