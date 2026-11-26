"""Functions in an address range, with better boundaries than the cached index (which only knows starts with the common
prologues): a `ret` followed by padding or by the instruction another routine branches to also ends a function.
   py -I _funcs.py LO HI [--calls] [--only-text]

Prints start, size, number of call sites, and (unless --only-text is off) the text-engine routines called."""
import sys, os, re, argparse
import numpy as np, capstone
sys.path.insert(0, os.path.abspath("tools"))
import arm64_re

ap = argparse.ArgumentParser()
ap.add_argument("lo")
ap.add_argument("hi")
ap.add_argument("--only-text", action="store_true", help="only functions that call the text engine")
ap.add_argument("--sizes", action="store_true", help="with the float constants built in integer instructions and fmov")
a = ap.parse_args()
im = arm64_re.Image("extract/exefs_update/main")
im.load()
lo, hi = arm64_re.num(a.lo), arm64_re.num(a.hi)
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
w = im.w
pc = im.pc
ins = {}
p = lo
while p < hi:
    part = list(md.disasm(im.flat[p:hi], p))
    if not part:
        p += 4
        continue
    for y in part:
        ins[y.address] = "%s %s" % (y.mnemonic, y.op_str)
    p = part[-1].address + 4
starts = set(int(x) for x in im.func_starts if lo <= int(x) < hi)
addrs = sorted(ins)
for i, ad in enumerate(addrs):
    t = ins[ad]
    if t == "ret" or t.startswith("b #") or re.match(r"^b main\+0x", t) or t.startswith("br ") or t.startswith("blr "):
        # the next instruction that is not padding begins a function (if something branches to it, or a prologue follows)
        j = i + 1
        while j < len(addrs) and ins[addrs[j]] in ("udf #0", "nop"):
            j += 1
        if j < len(addrs):
            starts.add(addrs[j])
src, dst = im.calls
starts = sorted(starts)
for k, s in enumerate(starts):
    e = starts[k + 1] if k + 1 < len(starts) else hi
    sel = (src >= s) & (src < e)
    tg = sorted(set(int(t) for t in dst[sel]))
    txt = [t for t in tg if 0x384000 <= t < 0x39e000]
    if a.only_text and not txt:
        continue
    nin = int(((dst >= s) & (dst < e)).sum())
    print("main+0x%-7x size %6d called-by %4d  text: %s" % (s, e - s, nin, " ".join("%x" % t for t in txt)))
