"""Rebuild a checked BLIF from its parent and the machine-readable changeset. Python standard library only."""
import hashlib,json,sys
from pathlib import Path
def digest(b):return hashlib.sha256(b).hexdigest()
def rows(b):
 text=b.decode('ascii').replace('\r\n','\n').replace('\\\n',' ')
 defs={};active=None;header=[]
 for r in text.splitlines():
    row=r.split('#')[0].strip()
    if not row:continue
    if row.startswith('.names'):
        active=row.split()[-1]
        if active in defs:raise ValueError(active)
        defs[active]=[row]
    elif row.startswith('.end'):break
    elif row.startswith('.'):header.append(row)
    else:defs[active].append(row)
 return header,defs
def run(spec,base,dest):
 p=json.loads(Path(spec).read_text())
 b=Path(base).read_bytes();assert digest(b)==p['from_sha256']
 hdr,db=rows(b)
 for key in p['drop']:del db[key]
 db.update(p['put'])
 assert sorted(db)==sorted(p['order'])
 result=('\r\n'.join(hdr+[s for k in p['order']for s in db[k]]+['.end',''])).encode('ascii')
 assert digest(result)==p['to_sha256']
 if Path(dest).exists():assert result==Path(dest).read_bytes()
 else:Path(dest).write_bytes(result)
 print('OK',dest,digest(result))
if __name__=='__main__':run(*sys.argv[1:])