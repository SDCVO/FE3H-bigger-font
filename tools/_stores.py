"""Every store to [reg, #OFFSET] in the program, any instruction form, grouped by function.   py -I _stores.py OFFSET [--field]"""
import sys, os, re, collections
import numpy as np, capstone
sys.path.insert(0, os.path.abspath("tools"))
import arm64_re
im = arm64_re.Image("extract/exefs_update/main"); im.load()
off = int(sys.argv[1], 0)
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
w = im.w
sel = np.nonzero((w >= 0x08000000) & (w < 0x40000000))[0]
starts = im.func_starts.tolist()
def fn(a): return int(starts[int(np.searchsorted(im.func_starts, a, side="right")) - 1])
rows = collections.defaultdict(list)
pat = re.compile(r"\[(x\d+), #%s\]$" % (hex(off)))
for i in sel.tolist():
    x = next(md.disasm(im.flat[i * 4:(i + 1) * 4], i * 4), None)
    if x and x.mnemonic.startswith("st") and pat.search(x.op_str) and not x.op_str.startswith("stlr"):
        rows[fn(i * 4)].append("%s %s" % (x.mnemonic, x.op_str))
print("%d functions store to [x, #0x%x]" % (len(rows), off))
for f in sorted(rows, key=lambda f: -int((im.calls[1] == f).sum())):
    k = int(np.searchsorted(im.func_starts, f, side="right")) - 1
    size = (starts[k + 1] if k + 1 < len(starts) else im.tsize) - f
    print("   main+0x%-7x size %5d callers %4d : %s" % (f, size, int((im.calls[1] == f).sum()), "; ".join(rows[f][:4])))
