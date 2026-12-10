#!/usr/bin/env python3 -I
"""headings + logo alt/title + external links of a raw html: imgs.py file [after-text]"""
import gzip,re,sys,html
s=(gzip.open if sys.argv[1].endswith('.gz') else open)(sys.argv[1],'rt',errors='replace').read()
s=re.sub(r'<(script|style)[^>]*>.*?</\1>','',s,flags=re.S)
if len(sys.argv)>2:
    i=s.find(sys.argv[2]); s=s[i:] if i>=0 else s
for m in re.finditer(r'<img[^>]*>|<a [^>]*href="http[^"]*"[^>]*>|<h[1-6][^>]*>.*?</h[1-6]>|<li[^>]*>.*?</li>|<p[^>]*>.*?</p>',s,flags=re.S):
    t=re.sub(r'\s+',' ',m.group(0))
    if t.startswith('<img'):
        a=re.search(r"alt=['\"]([^'\"]*)",t); ti=re.search(r"title=['\"]([^'\"]*)",t); sr=re.search(r"src=['\"]([^'\"]*)",t)
        print('IMG',a and a.group(1),'|',ti and ti.group(1),'|',(sr.group(1) if sr else '')[-50:])
    else: print(html.unescape(re.sub(r'<[^>]+>',' ',t) if not t.startswith('<a') else t)[:220])
