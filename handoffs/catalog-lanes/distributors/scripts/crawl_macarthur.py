#!/usr/bin/env python3 -I
"""MacArthur Co. public residential/commercial roofing catalogue lists (no login, no prices shown: isBuyable false).
Each list page embeds data-products JSON; only that JSON is kept (raw HTML is not stored: size cap).
usage: crawl_macarthur.py residential-roofing|commercial-roofing"""
import sys,os,re,json,html,time
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import fetch
ROOT=os.path.join(fetch.HERE,'..'); sec=sys.argv[1]
out=os.path.join(ROOT,'parsed',f'macarthur-{sec}.jsonl'); os.makedirs(os.path.dirname(out),exist_ok=True)
done=set()
if os.path.exists(out):
    done={json.loads(l)['page'] for l in open(out)}
p=0; last=None
while True:
    if p in done: p+=1; continue
    url=f'https://www.macarthurco.com/{sec}'+(f'?page={p}' if p else '')
    r=fetch.get(url)
    if r['status']!=200: print('stop',p,r['status']); break
    path=os.path.join(ROOT,r['path']); s=open(path,errors='replace').read(); os.remove(path)
    m=re.search(r'data-products="([^"]*)"',s)
    items=json.loads(html.unescape(m.group(1))) if m else []
    if p==0:
        tp=re.findall(r'\?page=(\d+)',s); last=max(map(int,tp)) if tp else 0
    open(out,'a').write(json.dumps({'page':p,'url':url,'fetched_at':r['fetched_at'],'items':[{k:v for k,v in i.items() if k in('itemNo','name','url','salesPriceUnitOfMeasure')} for i in items]})+'\n')
    print(p,len(items),flush=True)
    if not items or (last is not None and p>=last+1): break
    p+=1
