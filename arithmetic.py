"""Exact integer realization. The coefficient tables are computed before evaluation."""
import numpy as np
import json
from pathlib import Path
def chebyshev_rom():
    # Derivative and negative quadratic coefficient of the interpolating
    # quadratic at the 3 Chebyshev nodes on each 1/128 quarter-wave interval.
    # numpy.sinc(y) = sin(pi*y)/(pi*y).
    h=np.pi/512
    z=(np.arange(128)+.5)*2*h
    t=h*np.sqrt(3)/2
    k=2**17*np.pi*h*np.sin(z)*np.sinc(t/(2*np.pi))**2
    s=2**17*np.pi*np.cos(z)*np.sinc(t/np.pi)+k
    return np.floor(s).astype(np.int64), np.floor(k).astype(np.int64)
def chebyshev_T():
    # Constant term. At A=0 the interpolating value is slightly negative.
    # Truncation toward zero, then a half-output-unit offset (4 in this scale).
    h=np.pi/512
    z=(np.arange(128)+.5)*2*h
    t=h*np.sqrt(3)/2
    b=np.sin(z)-h*np.cos(z)*np.sinc(t/np.pi)-.5*h*h*np.sin(z)*np.sinc(t/(2*np.pi))**2

    return np.trunc((2**26)*b).astype(np.int64)+4
S,K=chebyshev_rom()
T=chebyshev_T()
def pred(a):
 a=np.asarray(a,dtype=np.int64)
 p=np.where(a&(1<<22),a,-a)&((1<<22)-1)
 A=p>>15
 X=p&32767
 D=S[A]-((K[A]*(X>>3))>>12)
 unsigned=(D*X+(T[A]<<14))>>17
 unsigned=np.where((a&((1<<23)-1))==0,1<<23,unsigned)
 neg=((a>>22)^(a>>23))&1
 return (unsigned*(1-2*neg))&((1<<25)-1)
if __name__=='__main__':
 from verify import AIG,input_columns,BLOCK_LOG
 ref=AIG()
 count=errors=badbits=0;f=[]
 for start,mask,ips in input_columns():
    a=np.arange(1<<BLOCK_LOG,dtype=np.int64)+start
    y=pred(a)
    z=np.zeros_like(a)
    for b,k in enumerate(ref.evaluate(ips,mask)):
        z|=np.unpackbits(np.frombuffer(k.to_bytes(len(a)//8,'little'),dtype=np.uint8),bitorder='little').astype(np.int64)<<b
    ix=np.flatnonzero(y!=z)
    count+=len(a);errors+=len(ix)
    if len(ix):
        badbits+=int(np.unpackbits((y^z).view('uint8')).sum())
        if not f:f=[int(a[ix[0]]),int(y[ix[0]]),int(z[ix[0]])]
 out=dict(tested=count,bits=count*25,wrong_words=errors,wrong_bits=badbits,first=f)
 print(out);Path(__file__).resolve().parent.joinpath('build','check_math.json').write_text(json.dumps(out,indent=2))
 assert count==2**24 and not errors
