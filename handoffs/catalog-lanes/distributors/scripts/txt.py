#!/usr/bin/env python3 -I
"""text dump of a raw html file: txt.py file [maxchars]"""
import gzip,re,html,sys
s=(gzip.open if sys.argv[1].endswith('.gz') else open)(sys.argv[1],'rt',errors='replace').read()
s=re.sub(r'<(script|style|noscript|svg)[^>]*>.*?</\1>','',s,flags=re.S)
s=re.sub(r'<a [^>]*href="([^"]*)"[^>]*>',lambda m:' [[%s]] '%m.group(1),s)
t=html.unescape(re.sub(r'<[^>]+>','\n',s))
t='\n'.join(l.strip() for l in t.split('\n') if l.strip())
print(t[:int(sys.argv[2]) if len(sys.argv)>2 else 6000])
