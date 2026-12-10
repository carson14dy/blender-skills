import sys,re,os
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from fetch import fetch
from view import text
def main_text(b, marks=('id="main-content"','<main','id="content"','class="entry-content"')):
    for m in marks:
        i=b.find(m)
        if i>=0:
            j=b.find('<footer',i); j = j if j>0 else len(b)
            return text(b[i:j])
    return text(b)
if __name__=='__main__':
    N=int(os.environ.get('N','3000'))
    for u in sys.argv[1:]:
        s,b=fetch(u); t=main_text(b); print('###',u,s,len(t)); print(t[:N])
        print('ALT:',[x for x in re.findall(r'<img[^>]+alt="([^"]+)"',b) if x][:40])
