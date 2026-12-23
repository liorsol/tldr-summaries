import json,os,re,shutil,subprocess,tempfile
from urllib.parse import urlparse,urljoin
A=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),'articles')
host=lambda u: urlparse(u).netloc.lower().removeprefix('www.')
S={f:json.load(open(f'{A}/{f}/summary.json')) for f in sorted(os.listdir(A)) if os.path.isfile(f'{A}/{f}/summary.json')}
have=lambda f: S[f].get('logo_file') and os.path.isfile(f"{A}/{f}/{S[f]['logo_file']}")
bydom={}
for f,s in S.items():
    if have(f): bydom.setdefault(host(s.get('source_url','')),f"{A}/{f}/{s['logo_file']}")
def get(url,dst):
    r=subprocess.run(['curl','-fsSL','--max-time','12','--max-filesize','3000000','--proto','=https,http','-A','Mozilla/5.0 (digest-reader)','-o',dst,url],capture_output=True)
    return r.returncode==0 and os.path.getsize(dst)>0
EXT={'image/png':'png','image/jpeg':'jpg','image/gif':'gif','image/svg+xml':'svg','image/webp':'webp','image/vnd.microsoft.icon':'ico','image/x-icon':'ico'}
tmp=tempfile.mkdtemp()
for f,s in S.items():
    hero=s.get('hero_file') and os.path.isfile(f"{A}/{f}/{s['hero_file']}")
    if have(f): continue
    u=s.get('source_url',''); d=host(u); out=None
    if d in bydom:
        out='logo'+os.path.splitext(bydom[d])[1]; shutil.copy(bydom[d],f'{A}/{f}/{out}')
    else:
        root=f'https://{urlparse(u).netloc}/'; cands=[]; page=f'{tmp}/{f}.html'
        if get(root,page):
            h=open(page,errors='replace').read()
            links=[t for t in re.findall(r'<link\b[^>]*>',h,re.I) if re.search(r'rel=["\'][^"\']*icon',t,re.I)]
            links.sort(key=lambda t:'apple-touch' not in t)
            cands=[urljoin(root,m.group(1).replace('&amp;','&')) for t in links if (m:=re.search(r'href=["\']([^"\']+)',t))]
        for c in cands+[root+'apple-touch-icon.png',root+'favicon.ico']:
            if not c.startswith('http'): continue
            p=f'{tmp}/{f}.img'
            if not get(c,p): continue
            mime=subprocess.run(['file','-b','--mime-type',p],capture_output=True,text=True).stdout.strip()
            if mime in EXT:
                out='logo.'+EXT[mime]; shutil.move(p,f'{A}/{f}/{out}'); break
    if out:
        s['logo_file']=out; json.dump(s,open(f'{A}/{f}/summary.json','w'),ensure_ascii=False,indent=2)
        bydom.setdefault(d,f'{A}/{f}/{out}')
    print(f,d,out)
