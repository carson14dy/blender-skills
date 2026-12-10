#!/usr/bin/env python3 -I
"""SRS key-suppliers page -> parsed/srs.json (supplier name, categories as tagged by SRS, page url)."""
import gzip,re,json,os,html
HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.join(HERE,'..')
log=[json.loads(l) for l in open(os.path.join(ROOT,'raw/fetch-log.jsonl'))]
r=[x for x in log if x['url'].endswith('/products/key-suppliers/')][-1]
s=gzip.open(os.path.join(ROOT,r['path']),'rt',errors='replace').read()
out=[]
for m in re.finditer(r'data-supplier-name="[^"]*" data-supplier-categories="([^"]*)">\s*<a[^>]*href="([^"]*)".*?srs_company_name[^>]*>\s*([^<]*?)\s*</div>',s,flags=re.S):
    cats=[c.split('.')[-1] for c in m.group(1).split(',') if c]
    out.append({'brand':html.unescape(m.group(3)).strip(),'categories':cats,'url':'https://www.srsdistribution.com'+m.group(2)})
json.dump({'url':r['url'],'fetched_at':r['fetched_at'],'suppliers':out},open(os.path.join(ROOT,'parsed/srs.json'),'w'),indent=1)
import collections; c=collections.Counter(x for o in out for x in o['categories']); print(len(out),c)
