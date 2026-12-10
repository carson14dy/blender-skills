import sys,re
sys.path.insert(0,__file__.rsplit('/',1)[0])
from fetch import fetch
from view import text
import os
start=os.environ.get('START','[[/]] Home')
N=int(os.environ.get('N','4000'))
for u in sys.argv[1:]:
    s,b=fetch(u)
    t=text(b)
    i=t.find(start)
    print('###',u,s); print((t[i:] if i>=0 else t)[:N])
