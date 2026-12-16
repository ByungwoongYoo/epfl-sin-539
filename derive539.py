"""Synthesize the 539-LUT file from the 540-LUT parent, without a downloaded truth table or search tool.
Address bit j corresponds to pin j, with pin 0 the least significant bit.
"""
from replay import rows, digest
from pathlib import Path
from itertools import product
import json,sys
def fn(db,k):
 ps=db[k][0].split()[1:-1]
 t=[0]*(1<<len(ps))
 for row in db[k][1:]:
  tag,bit=row.split()
  assert '-'not in tag and bit=='1'
  t[int(tag[::-1],2)]=1
 return lambda *x:t[sum(u<<j for j,u in enumerate(x))]
def build(src,out):
 raw=Path(src).read_bytes()
 assert digest(raw)=='8ffd6ca721f5cfea218c1ed57108ae8661809b15b7fa418ba576191b58bfb165'
 header,db=rows(raw)
 order=list(db)
 old={k:fn(db,k)for k in ['w_97','u14_1','w_107','sin[1]','u14_18','c_low2','sin[0]']}
 def pins(k):return db[k][0].split()[1:-1]
 def write(k,ps,f):
  assert 2<=len(ps)<=6 and len(ps)==len(set(ps))
  new=['.names '+' '.join(ps+[k])]
  for j in range(1<<len(ps)):
   x=format(j,'0%db'%len(ps))[::-1]
   if f(*map(int,x)):new.append(x+' 1')
  db[k]=new
 # Shift the sign XOR past the low output to free an input at sin[0].
 p=pins('w_97');assert p[4]=='w_0'
 for x in product([0,1],repeat=5):
  assert old['w_97'](*x[:4],0,x[4])^old['w_97'](*x[:4],1,x[4])==1
 write('w_97',p[:4]+p[5:],lambda a,b,c,d,e:old['w_97'](a,b,c,d,0,e))
 for k in ['w_107','sin[1]']:
  ps=pins(k); pos=ps.index('w_97');sg=ps.index('w_0')
  def rephase(*x):
   x=list(x);x[pos]^=x[sg]
   return old[k](*x)
  write(k,ps,rephase)
 # Add the low constant t0 inside the last product row.
 # r0 is the product's bit 0 before the extra constant. Toggle its next bit on (t0 & r0).
 assert pins('u14_1')==['w_449','w_458','w_226','w_238','w_13']
 def carry(a,b,c,d,x,t0):
  r0=a^(x&c)
  return old['u14_1'](a,b,c,d,x)^(t0&r0)
 write('u14_1',pins('u14_1')+['w_109'],carry)
 def lowest(phase,r3,not_t2,r2,t1,r1):
  return phase^r3^int((1-not_t2)+r2+(t1&r1)>=2)
 write('sin[0]',['w_97','u14_3','w_105','u14_2','w_106','u14_1'],lowest)
 del db['c_low2']
 # All low nibbles, offsets and phase choices, independent of the input distributions.
 checks=0
 for r,t,phase,s in product(range(16),range(8),range(2),range(2)):
  t0,t1,t2=t&1,t>>1&1,t>>2
  a=r&1
  b=old['c_low2'](t0,t1,a,0,0,r>>1&1)
  assert b==int((r&3)+(t&3)>=4)
  before=old['sin[0]'](1-t2,phase^s,s,r>>2&1,r>>3,b)
  y=r+t0
  after=lowest(phase,(y>>3)&1,1-t2,(y>>2)&1,t1,(y>>1)&1)
  assert before==after==(phase^(((r+t)>>3)&1))
  checks+=1
 # An old unreachable entry is needed for four inputs after the carry change.
 assert pins('u14_18')==['w_343','w_351','w_13','r13_266','u14_17','u14_h267']
 def fix(*x):return old['u14_18'](*x)^int(sum(v<<i for i,v in enumerate(x))==43)
 write('u14_18',pins('u14_18'),fix)
 blob=('\r\n'.join(header+[s for k in order if k in db for s in db[k]]+['.end',''])).encode('ascii')
 print('low checks',checks,'gates',len(db),'pins',sum(len(pins(k))for k in db),'sha256',digest(blob))
 assert digest(blob)=='ff5730ed8fc7347fdd8d0d393dba143a703035d83ce71cf0be2b042470ae8ade'
 if Path(out).exists():assert Path(out).read_bytes()==blob
 else:Path(out).write_bytes(blob)
if __name__=='__main__':build(*sys.argv[1:])