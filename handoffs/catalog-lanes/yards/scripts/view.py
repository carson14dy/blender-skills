import sys, re, html
sys.path.insert(0, __file__.rsplit('/',1)[0])
from fetch import fetch
def text(b):
    b=re.sub(r'(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>','',b)
    b=re.sub(r'(?i)<a [^>]*href="([^"]*)"[^>]*>',r' [[\1]] ',b)
    b=re.sub(r'(?s)<[^>]+>','\n',b)
    b=html.unescape(b)
    return re.sub(r'\n\s*\n+','\n',re.sub(r'[ \t]+',' ',b))
if __name__=='__main__':
    for u in sys.argv[1:]:
        s,b=fetch(u); print('###',u,s,len(b)); print(text(b)[:int(__import__("os").environ.get("N","6000"))])
