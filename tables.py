"""Check the shared decoders and synthesize the last two five-input tables."""
from functools import lru_cache
from pathlib import Path
from replay import rows


def signals(net):
    # Treat the seven folded address bits and the sign as independent.
    leaves = ["w_" + str(i) for i in [15, 16, 17, 18, 19, 20, 21, 0]]

    @lru_cache(None)
    def column(name):
        if name in leaves:
            j = leaves.index(name)
            return tuple((x >> j) & 1 for x in range(256))
        table = net[name]
        ps = table[0].split()[1:-1]
        ones = {r.split()[0] for r in table[1:]}
        assert all(set(t) <= {"0", "1"} and len(t) == len(ps) for t in ones)
        assert all(r.endswith(" 1") for r in table[1:])
        indices = zip(*(column(p) for p in ps))
        return tuple(int("".join(map(str, t)) in ones) for t in indices)

    return column


def shared_check(before, after):
    old, new = [rows(Path(p).read_bytes())[1] for p in (before, after)]
    c0, c1 = signals(old), signals(new)
    helpers = new["w_160"][0].split()[1:-1]
    assert len(helpers) == 6 and "w_h160" in old and "w_h160" not in new
    for k in helpers:
        consumer = k.replace("_h", "_")
        assert k in new[consumer][0].split()[1:-1]
        assert c0(consumer) == c1(consumer)
    assert c0("w_160") == c1("w_160")
    print("Six decoders and w_160 match on all 256 address/sign combinations")


def shrink(src, order_file, dest):
    header, net = rows(Path(src).read_bytes())
    old = signals(net)
    definitions = {"w_84": [44, 40, 82, 37, 41], "w_85": [44, 84, 40, 43, 47]}
    for name, ids in definitions.items():
        pins = ["w_" + str(i) for i in ids]
        result = {}
        for values, bit in zip(zip(*(old(p) for p in pins)), old(name)):
            addr = "".join(map(str, values))
            assert result.setdefault(addr, bit) == bit, "Conflicting values on new support"
        net[name] = [".names " + " ".join(pins + [name])]
        net[name] += [t + " 1" for t, bit in result.items() if bit]
        assert signals(net)(name) == old(name)
    order = Path(order_file).read_text(encoding="ascii").split()
    assert sorted(order) == sorted(net)
    body = [s for name in order for s in net[name]]
    data = "\r\n".join(header + body + [".end", ""]).encode("ascii")
    if Path(dest).exists():
        assert Path(dest).read_bytes() == data
    else:
        Path(dest).write_bytes(data)

