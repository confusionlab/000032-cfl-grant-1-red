import io,json,os,hashlib,zipfile,bisect,time
from pathlib import Path
BASE=Path('/Users/kihaahn/Library/CloudStorage/GoogleDrive-hello@confusionlab.com/My Drive/Projects/000032-cfl-grant-1-red/Full Project Backup - 2026-10-20')
DEST=Path('/Users/kihaahn/code/000032-cfl-grant-1-red')
M=json.load(open(Path(__file__).with_name('backup-manifest.json')));T=json.load(open(Path(__file__).with_name('backup-transport.json')))
class Pieces(io.RawIOBase):
 def __init__(self,record):
  self.parts=record['parts'];self.ends=[];self.position=0;self.handles={}
  for p in self.parts:self.ends.append((self.ends[-1] if self.ends else 0)+p['bytes'])
 def seekable(self):return True
 def readable(self):return True
 def tell(self):return self.position
 def seek(self,offset,whence=0):
  self.position=offset if whence==0 else self.position+offset if whence==1 else self.ends[-1]+offset
  return self.position
 def read(self,n=-1):
  if n<0:n=self.ends[-1]-self.position
  out=[]
  while n>0 and self.position<self.ends[-1]:
   i=bisect.bisect_right(self.ends,self.position);start=self.ends[i-1] if i else 0;offset=self.position-start;take=min(n,self.ends[i]-self.position)
   if i not in self.handles:
    p=BASE/self.parts[i]['name']
    if not p.exists():
     hits=list(BASE.glob('Pieces-*/'+p.name))
     if len(hits)!=1:raise RuntimeError(('Missing part',p.name))
     p=hits[0]
    print('READ PIECE',p.relative_to(BASE),flush=True);self.handles[i]=open(p,'rb')
   f=self.handles[i];f.seek(offset);b=f.read(take)
   if len(b)!=take:raise RuntimeError('Short piece read')
   out.append(b);self.position+=take;n-=take
  return b''.join(out)
 def close(self):
  for f in self.handles.values():f.close()
  super().close()
def restore(names):
 files=[f for f in M['files'] if f['root']=='repo' and f['path'] in names];zips={};reports=[]
 for index,f in enumerate(files):
  path=DEST/f['path'];path.parent.mkdir(parents=True,exist_ok=True)
  if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest()==f['sha256']:continue
  with path.with_suffix(path.suffix+'.restoring').open('wb') as out:
   sha=hashlib.sha256();count=0
   for d in f['chunks']:
    a=M['chunks'][d]['archive']
    if a not in zips:
     rec=next(r for r in T['files'] if r['name']==a);zips[a]=zipfile.ZipFile(Pieces(rec))
    data=zips[a].read(d)
    if hashlib.sha256(data).hexdigest()!=d:raise RuntimeError('Chunk hash mismatch')
    sha.update(data);out.write(data);count+=len(data)
  if sha.hexdigest()!=f['sha256'] or count!=f['bytes']:raise RuntimeError('File hash mismatch')
  path.with_suffix(path.suffix+'.restoring').rename(path);reports.append({'path':f['path'],'sha256':f['sha256'],'bytes':count})
  print('RESTORED',index+1,len(files),f['path'],count,flush=True)
 for z in zips.values():z.close()
 return reports
if __name__=='__main__':
 import sys
 names=set(json.load(open(sys.argv[1])))
 report=restore(names)
 Path(sys.argv[1]+'.verified.json').write_text(json.dumps(report,indent=2));print('DONE',len(report),flush=True)
