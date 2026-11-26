"""Find instructions by a regex over capstone's "mnemonic op_str" text, grouped by function.
   py -I _find.py REGEX [--lo LO --hi HI] [--func FUNC] [--ctx N] [--limit N] [--count-only]

Without a range the whole text segment is decoded. Addresses may be given as main+0x... numbers."""
import sys, os, re, argparse
import numpy as np, capstone
sys.path.insert(0, os.path.abspath("tools"))
import arm64_re

ap = argparse.ArgumentParser()
ap.add_argument("regex")
ap.add_argument("--lo")
ap.add_argument("--hi")
ap.add_argument("--func")
ap.add_argument("--ctx", type=int, default=0, help="instructions of context on each side")
ap.add_argument("--limit", type=int, default=60, help="most matches to print")
ap.add_argument("--count-only", action="store_true")
a = ap.parse_args()
im = arm64_re.Image("extract/exefs_update/main")
im.load()
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
if a.func:
    lo = arm64_re.num(a.func)
    k = int(np.searchsorted(im.func_starts, lo, side="right")) - 1
    hi = int(im.func_starts[k + 1]) if k + 1 < len(im.func_starts) else im.tsize
    if a.hi:
        hi = arm64_re.num(a.hi)
else:
    lo = arm64_re.num(a.lo) if a.lo else 0
    hi = arm64_re.num(a.hi) if a.hi else im.tsize
rx = re.compile(a.regex)
ins = []
p = lo
while p < hi:  # capstone stops at the first word it cannot decode: skip such words and go on
    part = list(md.disasm(im.flat[p:hi], p))
    if not part:
        p += 4
        continue
    ins.extend(part)
    p = part[-1].address + 4
hits = [i for i, y in enumerate(ins) if rx.search("%s %s" % (y.mnemonic, y.op_str))]
funcs = {}
for i in hits:
    funcs.setdefault(int(im.func(ins[i].address)[0]), []).append(i)
print("%d matches in %d functions" % (len(hits), len(funcs)))
if a.count_only:
    sys.exit()
per = max(1, a.limit // max(1, len(funcs)))
for f, idxs in sorted(funcs.items()):
    print("---- function main+0x%x: %d" % (f, len(idxs)))
    shown = 0
    for i in idxs:
        if shown >= per:
            print("   ...")
            break
        for j in range(max(0, i - a.ctx), min(len(ins), i + a.ctx + 1)):
            y = ins[j]
            print("   %s main+0x%-7x %s %s" % (">" if j == i else " ", y.address, y.mnemonic, y.op_str))
        shown += 1
