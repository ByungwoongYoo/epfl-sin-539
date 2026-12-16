# EPFL sin in 539 LUTs

Byungwoong Yoo, Independent Researcher ([ORCID](https://orcid.org/0009-0002-1797-3100))

[sin_size_2027.blif](sin_size_2027.blif) implements the EPFL arithmetic/sin benchmark. It has 539 live single-output lookup tables with at most six inputs each, 88 logic levels and 3,119 LUT input connections. The count includes every LUT input once per use. The depth is a logic count. Physical timing and minimum possible size remain open.

## Reproduce the result

From this directory, use Python 3.10 or newer with assertions enabled.

```sh
python -B reproduce.py
```

The first run downloads two files from pinned public GitHub commits and checks their SHA-256 hashes. For offline use, put the [starting BLIF](https://raw.githubusercontent.com/michielkosters/benchmarks/f95ba4002305f3ec3e61da60b03adbb7449e6076/best_results/size/sin_size_2027.blif) in `build/pr126.blif` and the [EPFL reference](https://raw.githubusercontent.com/lsils/benchmarks/82d8cc6910419298e713a46644ed59fd3df53038/arithmetic/sin.aig) in `build/reference.aig`. The main run uses only the Python standard library.

The script builds `build/rebuilt.blif` without reading the submitted circuit, then compares the files byte for byte if both are present. It checks all 16,777,216 inputs against the original AIG in declared port order, with bit 0 first. My run found zero mismatches across 419,430,400 output bits. See `build/verify_rebuilt.json` after running the check. The SHA-256 of the submitted BLIF is

```text
4b99c81a9ee62d028425bc9b59463329e96f5c40315e33462d4ea2c8e5032ca3
```

Use `python -B reproduce.py --build-only` to skip the exhaustive check. After a full run, `python -B arithmetic.py` optionally checks the integer model below against the same AIG. That second check requires NumPy.

## Design

I started with Alexandra Perebikovsky's 572-LUT circuit for Kvanta in [EPFL pull request 126](https://github.com/lsils/benchmarks/pull/126). It has 89 levels and 3,343 input connections. The changes save 33 LUTs, one level and 224 connections relative to that file. These comparisons are local measurements.

### Use the range of the folded input

The circuit computes a fixed 25-bit function. To see which products can arise, fold the phase into a quarter wave. For input word `a`, the following uses zero-based bit indices. The table definitions and the signed endpoint cases are in [arithmetic.py](arithmetic.py).

```text
p = (a if bit22(a) else -a) mod 2^22
A = p >> 15
X = p mod 2^15
D = S[A] - ((K[A] * (X >> 3)) >> 12)
magnitude = (D * X + (T[A] << 14)) >> 17
if a mod 2^23 == 0, set magnitude to 2^23
negate if bit22(a) XOR bit23(a), then reduce modulo 2^25
```

The folded input lets several bits share carry logic. It also restricts which multiplier inputs occur together. I used those restrictions to replace part of the product network and combined the last product row with the addition of a table value. The replacement only needs to work on the inputs that this circuit can supply.

### Make six table decoders share one more output

Each of six decoders uses five side inputs and a helper bit. At fixed side inputs, two addresses that require different output bits must receive different helper bits. The resulting parity constraints leave some helper assignments free. I chose the assignments jointly so that the six helpers also determine `w_160`. This removed its dedicated helper and reduced the count from 541 to 540. [tables.py](tables.py) checks all seven outputs on 256 combinations of the address and sign bits.

### Absorb the low carry

In the 540-LUT circuit, moving a sign XOR out of `w_97` and compensating at its consumers frees a pin at `sin[0]`. Write `r = (D * X) >> 14` and let `t0`, `t1` and `t2` be the low bits of T. Inject `t0 AND bit0(r)` into the next sum bit using the spare pin of `u14_1`. With `y = r + t0`, the carry into bit 3 is then the majority of `t2`, `bit2(y)` and `t1 AND bit1(y)`. The output LUT can compute that carry directly. This removes `c_low2`.

The change also makes address 43 of `u14_18` reachable on four input words. Its value must be one. [derive539.py](derive539.py) makes that correction and checks 512 assignments of the low-bit identity. Finally, [tables.py](tables.py) derives five-input tables for `w_84` and `w_85` in place of two six-input tables.

## What the code reproduces

The numbered JSON files in `edits/` record the selected changes from 572 through 540 LUTs. They include the input and output hashes for each step. The code reconstructs that sequence, computes the 539-LUT transformation and regenerates the two smaller tables. The last text file fixes the order of the BLIF blocks. The exploratory search that selected the earlier changes is outside this replay.

ChatGPT Pro contributed the 235-LUT partial-product circuit and the low-carry optimization. Google Gemini suggested combining the last product row with the table addition. I used OpenAI Codex to develop the circuit locally, implement and run the checks, and draft the documentation.

The starting circuit and the reference come from the [benchmark fork](https://github.com/michielkosters/benchmarks/tree/f95ba4002305f3ec3e61da60b03adbb7449e6076) and the [EPFL benchmark repository](https://github.com/lsils/benchmarks/tree/82d8cc6910419298e713a46644ed59fd3df53038). Their MIT notice is reproduced in [UPSTREAM-LICENSE.txt](UPSTREAM-LICENSE.txt).
