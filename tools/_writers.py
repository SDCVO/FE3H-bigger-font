import sys, os, re, collections
import numpy as np, capstone
sys.path.insert(0, os.path.abspath("tools"))
import arm64_re
im = arm64_re.Image("extract/exefs_update/main"); im.load()
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
LO, HI = int(sys.argv[1], 0), int(sys.argv[2], 0)
offs = [int(x, 0) for x in sys.argv[3:]]
ins = list(md.disasm(im.flat[LO:HI], LO))
starts = im.func_starts.tolist()
def fn(a): return int(starts[int(np.searchsorted(im.func_starts, a, side="right")) - 1])
mem = re.compile(r"\[(x\d+)(?:, #(-?0x[0-9a-f]+|-?\d+))?\]$")
hits = collections.defaultdict(list)
for x in ins:
    if x.mnemonic.startswith("st"):
        m = mem.search(x.op_str)
        if not m or m.group(1) in ("sp", "x29") or m.group(2) is None:
            continue
        off = int(m.group(2), 0)
        if off in offs and int(off) > 0:
            hits[fn(x.address)].append("+0x%x %s" % (off, x.mnemonic))
for f in sorted(hits):
    print("   main+0x%-7x (%3d callers, size %5d): %s" % (f, int((im.calls[1] == f).sum()), fn(f + 0x40000) - f if False else 0, "; ".join(hits[f][:10])))
