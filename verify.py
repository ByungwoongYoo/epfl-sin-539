"""EPFL sin verification (Python 3.10+, standard library only).

Usage: python -B verify.py sin_size_2027.blif [candidate.blif ...]
Run reproduce.py first to populate build/reference.aig.
Input number x uses a[i]=(x>>i)&1. Output bit j is the jth declared PO.
No fitting/permutations. Signature for each PO: SHA256 of the bit vector
x=0..2^24-1 in ascending order, first bit in each byte at the LSB.
Exhaustive, direct vector comparisons determine equality, not signatures.
"""
from __future__ import annotations
import argparse
from collections import Counter
from graphlib import TopologicalSorter
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from time import perf_counter

SOURCE = Path(__file__).resolve().parent / 'build' / 'reference.aig'
AIG_SHA256 = 'e1a649d2eca27337787cb4aed79abe120f49597975beaed8bffd6a329c2664b3'
BLOCK_LOG = 17
N = 24
OUTPUTS = 25

def require(ok, message):
    if not ok:
        raise ValueError(message)

def delta(stream):
    value = 0
    for shift in range(0, 36, 7):
        cur = stream.read(1)
        require(len(cur) == 1, 'truncated AIGER varint')
        value |= (cur[0] & 127) << shift
        if cur[0] < 128:
            return value
    raise ValueError('bad AIGER varint')

class AIG:
    def __init__(self):
        raw = SOURCE.read_bytes()
        require(sha256(raw).hexdigest() == AIG_SHA256, 'wrong EPFL input AIG')
        stream = BytesIO(raw)
        ident, *fields = stream.readline().split()
        maximum, ni, nl, no, ng = map(int, fields)
        require(ident == b'aig' and (ni, nl, no) == (N, 0, OUTPUTS) and maximum == ni + ng,
                'unsupported AIG header')
        self.out = [int(stream.readline()) for _ in range(no)]
        require(all(0 <= x <= 2*maximum+1 for x in self.out), 'bad output literal')
        self.gates = []
        for i in range(1 + ni, 1 + maximum):
            hi = 2*i - delta(stream)
            lo = hi - delta(stream)
            require(0 <= lo <= hi < 2*i, 'bad AND indices')
            self.gates.append((lo,hi))
        names = {}
        for line in stream:
            if line.strip() == b'c':
                break
            key, name = line.decode('ascii').strip().split(maxsplit=1)
            names[key] = name
        self.inames = [names['i'+str(i)] for i in range(ni)]
        self.onames = [names['o'+str(i)] for i in range(no)]

    def evaluate(self, inputs, mask):
        # Literal 2*i is positive, and 2*i+1 its complement.
        table = [0,mask]
        for v in inputs:
            table.append(v)
            table.append(mask ^ v)
        for a,b in self.gates:
            v = table[a] & table[b]
            table.append(v)
            table.append(mask ^ v)
        return [table[p] for p in self.out]

class BLIF:
    def __init__(self, path):
        raw = path.read_bytes()
        self.hash = sha256(raw).hexdigest()
        self.inames, self.onames = [], []
        gates = {}
        lhs = None
        model = end = False
        for line in raw.decode('utf-8-sig').replace('\r\n','\n').replace('\\\n',' ').splitlines():
            pieces = line.partition('#')[0].split()
            if not pieces:
                continue
            require(not end, 'trailing BLIF content')
            op, *rest = pieces
            if op.startswith('.'):
                lhs = None
            if op == '.model':
                require(not model and len(rest)==1,'model count')
                model = True
            elif op == '.inputs':
                self.inames.extend(rest)
            elif op == '.outputs':
                self.onames.extend(rest)
            elif op == '.names':
                ports, lhs = rest[:-1], rest[-1]
                require(lhs not in gates and len(set(ports)) == len(ports), f'duplicate driver or pin {lhs}')
                require(len(ports)<=6,f'not LUT-6 at {lhs}')
                gates[lhs] = (ports, [])
            elif op == '.end':
                end = True
            else:
                require(lhs is not None and not op.startswith('.'), 'unsupported BLIF line '+line)
                ports, rows = gates[lhs]
                if not ports:
                    require(len(pieces)==1 and op in ('0','1'), 'bad constant')
                    bits, value = '',op
                else:
                    require(len(pieces)==2, 'bad cube '+line)
                    bits,value=pieces
                    require(len(bits)==len(ports) and set(bits)<=set('01-') and value in ('0','1'), 'invalid cube '+line)
                require(not rows or value==rows[0][1], 'mixed ON/OFF tables unsupported')
                rows.append((bits,value))
        require(model and end, 'incomplete BLIF')
        require(len(set(self.inames))==len(self.inames)==N and len(set(self.onames))==len(self.onames)==OUTPUTS,
                'wrong PI/PO count')
        require(not set(self.inames).intersection(gates),'PI reassigned')
        names = set(gates).union(self.inames)
        require(set(self.onames)<=names and all(set(p)<=names for p,_ in gates.values()), 'undriven net')
        order = list(TopologicalSorter({lhs:ports for lhs,(ports,rows) in gates.items()}).static_order())
        live = set(self.onames)
        for name in reversed(order):
            if name in live and name in gates:
                live.update(gates[name][0])
        index = {s:i for i,s in enumerate(self.inames)}
        depth = dict.fromkeys(self.inames,0)
        hist = Counter()
        self.code = []
        for name in order:
            if name not in gates:
                continue
            ports, rows = gates[name]
            # ABC output buffers and complemented wires use no extra LUT.
            depth[name] = max((depth[k] for k in ports), default=0) + int(len(ports)>1)
            hist[len(ports)] += 1
            index[name] = len(index)
            program = []
            for bits,_ in rows:
                program.append(tuple(2*index[p] + (c=='0') for p,c in zip(ports,bits) if c!='-'))
            self.code.append((program, bool(rows and rows[0][1]=='0')))
        self.out = [index[k] for k in self.onames]
        dead = sorted(set(gates)-live)
        self.stats = dict(names=len(gates),fanin_histogram=dict(sorted(hist.items())),
                          lut6_count=sum(n for k,n in hist.items() if k>1),
                          max_fanin=max(hist,default=0),depth=max(depth[p] for p in self.onames),
                          output_depths=[depth[p] for p in self.onames],
                          unary_internal=sorted(k for k,(p,_) in gates.items() if len(p)==1 and k not in self.onames),
                          dead_nodes=dead,
                          live_lut6_count=sum(len(gates[p][0])>1 for p in live.intersection(gates)))
    def evaluate(self, inputs, mask):
        values = []
        for v in inputs:
            values.append(v)
            values.append(mask ^ v)
        for cubes,off in self.code:
            total = 0
            for cube in cubes:
                term = mask
                for pos in cube:
                    term &= values[pos]
                total |= term
            value = (mask ^ total) if off else total
            values.append(value)
            values.append(value ^ mask)
        return [values[2*i] for i in self.out]

def input_columns():
    block = 1 << BLOCK_LOG
    mask = (1 << block) - 1
    base = []
    for bit in range(BLOCK_LOG):
        h = 1 << bit
        # 0 for h columns, then 1 for h, repeating.
        base.append((mask // ((1 << h)+1)) << h)
    require(all(v.bit_count()==block//2 for v in base), 'input code generation')
    for start in range(0, 1 << N, block):
        yield start, mask, base+[mask if (start>>k)&1 else 0 for k in range(BLOCK_LOG,N)]

def compare(paths):
    t0 = perf_counter()
    root = AIG()
    candidates = [BLIF(p) for p in paths]
    dig = [sha256() for _ in root.out]
    states = [dict(mismatching_input_words=0,first_error=None,output_bit_errors=[0]*OUTPUTS)
              for _ in candidates]
    for start,mask,inputs in input_columns():
        expected = root.evaluate(inputs,mask)
        for h,o in zip(dig,expected):
            h.update(o.to_bytes(1<<(BLOCK_LOG-3),'little'))
        for net,state in zip(candidates,states):
            actual = net.evaluate(inputs,mask)
            accum = 0
            for j,(a,e) in enumerate(zip(actual,expected)):
                differences = a ^ e
                state['output_bit_errors'][j] += differences.bit_count()
                accum |= differences
            if accum:
                state['mismatching_input_words'] += accum.bit_count()
                if state['first_error'] is None:
                    pos = (accum & -accum).bit_length()-1
                    def unpack(vec):
                        return sum(((v>>pos)&1)<<j for j,v in enumerate(vec))
                    state['first_error'] = dict(input=start+pos, expected=unpack(expected), got=unpack(actual))
    elapsed = perf_counter()-t0
    ok = True
    for path,net,s in zip(paths,candidates,states):
        valid = s['mismatching_input_words']==0
        record = dict(target=path.name, target_sha256=net.hash, input_words=1<<N,output_bits_compared=OUTPUTS*(1<<N),
                      reference='EPFL arithmetic/sin.aig',reference_sha256=AIG_SHA256,
                      reference_inputs=root.inames,reference_outputs=root.onames,
                      blif_inputs=net.inames,blif_outputs=net.onames,order='declared, LSB first, zero permutations',
                      reference_output_sha256=[h.hexdigest() for h in dig],equivalent=valid,
                      **net.stats, **s)
        dest = Path('verify_'+path.stem+'.json')
        dest.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
        print(path, 'equivalent',valid, 'LUTs',record['lut6_count'],'depth',record['depth'],
              'dead',len(record['dead_nodes']),'histogram',record['fanin_histogram'],
              'errors',record['mismatching_input_words'],s['first_error'], '->',dest,flush=True)
        ok &= valid
    print('Wall seconds for entire comparison',round(elapsed,2))
    return ok

if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('blif',nargs='+',type=Path)
    raise SystemExit(0 if compare(p.parse_args().blif) else 1)
