"""For every call of a routine that takes its text size as float arguments (default: main+0x5c5e40, the framed-text routine,
where v2 = v3 = the font size): the calling function and the size pair the caller passes, when it can be read from constants
(fmov immediates, floats loaded from the module's data, or copies of those).
   py -I _argsizes.py [--target 0x5c5e40] [--lo LO --hi HI] [--sizes 30,28]"""
import argparse, os, re, struct, sys
import numpy as np, capstone
sys.path.insert(0, os.path.abspath("tools"))
import arm64_re

ap = argparse.ArgumentParser()
ap.add_argument("--target", default="0x5c5e40")
ap.add_argument("--lo", default="0")
ap.add_argument("--hi", default="0xafe320")
ap.add_argument("--sizes", help="only callers passing one of these comma-separated sizes")
a = ap.parse_args()
im = arm64_re.Image("extract/exefs_update/main")
im.load()
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
target = arm64_re.num(a.target)
src, dst = im.calls
sites = sorted(set(int(s) for s in np.asarray(src)[np.asarray(dst) == target] if arm64_re.num(a.lo) <= int(s) < arm64_re.num(a.hi)))


def text(ins, j):
    return "%s %s" % (ins[j].mnemonic, ins[j].op_str)


def decode(ins, j, reg, depth=0):
    """value of register `reg` before instruction j: ('f', float) | ('?', None)"""
    for k in range(j - 1, max(0, j - 200), -1):
        t = text(ins, k)
        m = re.match(r"^fmov %s, #(-?[\d.]+)$" % reg, t)
        if m:
            return ("f", float(m.group(1)))
        m = re.match(r"^mov v%s\.16b, v([sd]\d+)\.16b$" % reg[1:], t)
        if m and depth < 8:
            return decode(ins, k, m.group(1), depth + 1)
        m = re.match(r"^mov %s, ([sd]\d+)$" % reg, t)
        if m and depth < 8:
            return decode(ins, k, m.group(1), depth + 1)
        m = re.match(r"^ldr %s, \[x(\d+), #(0x[0-9a-f]+|\d+)\]$" % reg, t)
        if m:
            for q in range(k - 1, max(0, k - 4), -1):
                m2 = re.match(r"^adrp x%s, #(0x[0-9a-f]+|\d+)$" % m.group(1), text(ins, q))
                if m2:
                    off = int(m2.group(1), 0) + int(m.group(2), 0)
                    if off + 4 <= len(im.flat):
                        return ("f", struct.unpack_from("<f", im.flat, off)[0])
            return ("?", None)
        m = re.match(r"^fmov %s, w(\d+)$" % reg, t)
        if m:
            for q in range(k - 1, max(0, k - 8), -1):
                m3 = re.match(r"^movz w%s, #(0x[0-9a-f]+), lsl #16$" % m.group(1), text(ins, q))
                if m3:
                    return ("f", struct.unpack("<f", struct.pack("<I", int(m3.group(1), 0) << 16))[0])
            return ("?", None)
        # any other write to the register ends the search
        ops = t.split(",", 1)[0].split()
        if len(ops) >= 2 and ops[1] == reg and ops[0] not in ("cmp", "fcmp", "fccmp", "fcmpe"):
            return ("?", None)
    return ("?", None)


def fmt(v):
    return "%g" % v[1] if v[0] == "f" else "?"


rows = []
for s in sites:
    f = int(im.func(s)[0])
    k = int(np.searchsorted(im.func_starts, f, side="right")) - 1
    end = int(im.func_starts[k + 1]) if k + 1 < len(im.func_starts) else im.tsize
    ins = list(md.disasm(im.flat[f:end], f))
    j = next((q for q, y in enumerate(ins) if y.address == s), None)
    if j is None:
        continue
    rows.append((f, s, decode(ins, j, "s2"), decode(ins, j, "s3")))
want = [float(x) for x in a.sizes.split(",")] if a.sizes else None
shown = 0
for f, s, w, h in rows:
    if w[0] == "?" and h[0] == "?":
        continue
    if want and not ((w[0] == "f" and w[1] in want) or (h[0] == "f" and h[1] in want)):
        continue
    shown += 1
    print("main+0x%-7x in main+0x%-7x size {%s, %s}" % (s, f, fmt(w), fmt(h)))
print("%d call sites; %d with a constant size pair%s" % (len(rows), shown, "" if not want else " of %s" % a.sizes))
