"""Stores whose byte range covers a structure offset (wider stores and copies included), grouped by function.   py -I _covers.py OFFSET [--ui LO HI]"""
import sys, os, re, collections
import numpy as np, capstone
sys.path.insert(0, os.path.abspath("tools"))
import arm64_re
im = arm64_re.Image("extract/exefs_update/main"); im.load()
off = int(sys.argv[1], 0)
lo, hi = (int(sys.argv[3], 0), int(sys.argv[4], 0)) if len(sys.argv) > 4 else (0, im.tsize)
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
w = im.w
sel = np.nonzero((w >= 0x08000000) & (w < 0x40000000) & (im.pc >= lo) & (im.pc < hi))[0]
starts = im.func_starts.tolist()
def fn(a): return int(starts[int(np.searchsorted(im.func_starts, a, side="right")) - 1])
rows = collections.defaultdict(list)
mem = re.compile(r"\[(x\d+)(?:, #(-?0x[0-9a-f]+|-?\d+))?\](!?)$")
for i in sel.tolist():
    x = next(md.disasm(im.flat[i * 4:(i + 1) * 4], i * 4), None)
    if not x or not x.mnemonic.startswith("st") or x.mnemonic.startswith(("stlr", "stxr", "stxp", "stl")):
        continue
    if x.op_str.startswith("sp") or ", sp," in x.op_str or "[sp" in x.op_str:
        continue
    m = mem.search(x.op_str)
    if not m or m.group(2) is None or m.group(3):
        continue
    o = int(m.group(2), 0)
    size = {"strb": 1, "strh": 2, "str": 4 if x.op_str.split(", ")[0][0] in "wx" else 16 if x.op_str.split(", ")[0].startswith("q") else 4 if x.op_str.split(", ")[0][0] == "s" else 8,
            "stp": 2 * (4 if x.op_str.split(", ")[0][0] in "wx" else 16 if x.op_str.split(", ")[0].startswith("q") else 4 if x.op_str.split(", ")[0][0] == "s" else 8),
            "stur": 4 if x.op_str.split(", ")[0][0] in "wx" else 16 if x.op_str.split(", ")[0].startswith("q") else 4 if x.op_str.split(", ")[0][0] == "s" else 8}.get(x.mnemonic, 0)
    if o <= off < o + size and o != off:
        rows[fn(i * 4)].append("%s %s" % (x.mnemonic, x.op_str))
print("%d functions have a wider store covering +0x%s" % (len(rows), hex(off)))
for f in sorted(rows, key=lambda f: -int((im.calls[1] == f).sum())):
    k = int(np.searchsorted(im.func_starts, f, side="right")) - 1
    size = (starts[k + 1] if k + 1 < len(starts) else im.tsize) - f
    print("   main+0x%-7x size %5d callers %4d : %s" % (f, size, int((im.calls[1] == f).sum()), "; ".join(sorted(set(rows[f]))[:5])))
