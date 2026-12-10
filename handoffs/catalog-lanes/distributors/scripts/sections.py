#!/usr/bin/env python3 -I
"""heading -> [(img alt/title, link host)] for brand-logo pages: sections.py file [start-marker]"""
import gzip,re,sys,html,urllib.parse
s=(gzip.open if sys.argv[1].endswith('.gz') else open)(sys.argv[1],'rt',errors='replace').read()
s=re.sub(r'<(script|style)[^>]*>.*?</\1>','',s,flags=re.S)
if len(sys.argv)>2:
    i=s.find(sys.argv[2]); s=s[i:] if i>=0 else s
for m in re.finditer(r'<h[1-6][^>]*>(.*?)</h[1-6]>|<a [^>]*href=["\']([^"\']*)["\'][^>]*>(.*?)</a>',s,flags=re.S):
    if m.group(1) is not None: print('\n##',html.unescape(re.sub(r'<[^>]+>','',m.group(1))).strip())
    else:
        href=m.group(2); inner=m.group(3)
        im=re.search(r"<img[^>]*>",inner)
        if im and href.startswith('http'):
            t=im.group(0); a=re.search(r"alt=['\"]([^'\"]*)",t); ti=re.search(r"title=['\"]([^'\"]*)",t)
            print('  ',(a.group(1) if a else ''),'|',(ti.group(1) if ti else ''),'|',urllib.parse.urlparse(href).netloc)
