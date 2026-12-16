"""Recreate the 539-LUT EPFL sin implementation and test every input."""
import argparse
import json
import os
from pathlib import Path
from urllib.request import urlopen

import derive539
from replay import digest, run
import verify
from tables import shared_check, shrink

ROOT = Path(__file__).resolve().parent
WORK = ROOT / "build"
PR = "https://raw.githubusercontent.com/michielkosters/benchmarks/f95ba4002305f3ec3e61da60b03adbb7449e6076/best_results/size/sin_size_2027.blif"
AIG = "https://raw.githubusercontent.com/lsils/benchmarks/82d8cc6910419298e713a46644ed59fd3df53038/arithmetic/sin.aig"
PARENT = "d3db00ca8633393e60fb16ada1ea189965661b8f83d9d0c589da7c20da7622ad"
TARGET = "4b99c81a9ee62d028425bc9b59463329e96f5c40315e33462d4ea2c8e5032ca3"


def obtain(name, url, sha):
    path = WORK / name
    if not path.exists():
        with urlopen(url, timeout=45) as source:
            data = source.read()
        if digest(data) != sha:
            raise ValueError(f"Unexpected download for {url}")
        path.write_bytes(data)
    if digest(path.read_bytes()) != sha:
        raise ValueError(f"Incorrect cached file {path}")
    return path


def main():
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled (no -O).")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-only", action="store_true", help="Skip the AIG comparison")
    args = parser.parse_args()
    WORK.mkdir(exist_ok=True)
    os.chdir(WORK)
    prev = obtain("pr126.blif", PR, PARENT)
    stages = ["01_553", "02_548", "03_544", "04_544", "05_542", "06_541", "07_540"]
    for step in stages:
        new = WORK / (step + ".blif")
        run(ROOT / "edits" / (step + ".json"), prev, new)
        prev = new
    shared_check("06_541.blif", "07_540.blif")
    derive539.build(prev, "08_539.blif")
    out = Path("rebuilt.blif")
    shrink("08_539.blif", ROOT / "edits" / "09_order.txt", out)
    data = out.read_bytes()
    assert digest(data) == TARGET
    packaged = ROOT / "sin_size_2027.blif"
    if packaged.exists():
        assert data == packaged.read_bytes(), "Packaged and reconstructed BLIF differ"
    if args.build_only:
        return
    verify.SOURCE = obtain("reference.aig", AIG, verify.AIG_SHA256)
    if not verify.compare([out]):
        raise SystemExit("AIG comparison failed")
    r = json.loads(Path("verify_rebuilt.json").read_text(encoding="utf-8"))
    pins = sum(int(k)*v for k,v in r["fanin_histogram"].items())
    assert (r["names"], r["live_lut6_count"], r["depth"], pins) == (539, 539, 88, 3119)
    assert not r["dead_nodes"] and r["max_fanin"] == 6
    assert (r["input_words"], r["output_bits_compared"]) == (2**24, 25*2**24)
    print("PASS", TARGET, "input pins", pins)


if __name__ == "__main__":
    main()

