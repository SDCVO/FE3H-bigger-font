"""Functions that store floats to several of the given structure offsets through one register: the setters of a record's fields."""
import sys, os, re, collections
import numpy as np, capstone
sys.path.insert(0, os.path.abspath("tools"))
import arm64_re
im = arm64_re.Image("extract/exefs_update/main"); im.load()
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
offs = [int(x, 0) for x in sys.argv[1:]]
w = im.w
is_st = ((w & 0xFFC00000) == 0xBD000000) | ((w & 0xFFC00000) == 0x2D000000)          # str s / stp s, base register, immediate offset
rn = (w >> 5) & 31
cand = np.nonzero(is_st & (rn != 31))[0].tolist()
starts = im.func_starts.tolist()
def fn(a): return int(starts[int(np.searchsorted(im.func_starts, a, side="right")) - 1])
by = collections.defaultdict(lambda: collections.defaultdict(set))
for i in cand:
    x = next(md.disasm(im.flat[i * 4:(i + 1) * 4], i * 4), None)
    if x is None or x.mnemonic not in ("str", "stp", "stur"):
        continue
    m = re.search(r"\[(x\d+), #(-?0x[0-9a-f]+|-?\d+)\]", x.op_str)
    if m and x.op_str.split(", ")[0][0] == "s":
        off = int(m.group(2), 0)
        if off in offs:
            by[fn(i * 4)][m.group(1)].add(off)
for f in sorted(by):
    for b, o in by[f].items():
        if len(o) >= 2:
            k = int(np.searchsorted(im.func_starts, f, side="right")) - 1
            size = (starts[k + 1] if k + 1 < len(starts) else im.tsize) - f
            print("   main+0x%-7x size %5d callers %4d base %-4s writes %s" % (f, size, int((im.calls[1] == f).sum()), b, " ".join("+0x%x" % v for v in sorted(o))))
