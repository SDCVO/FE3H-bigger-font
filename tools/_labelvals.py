"""Every store of a register to [x+OFF] (default 0x290, the label window's integer font size) in an address range, with the
value the register holds there: an integer constant (movz / movk), a float constant, a value read from the module's data, or
a copy of another register. With --ctx N the defining instructions are printed for the stores whose value is not known.
   py -I _labelvals.py [--off 0x290] [--lo LO --hi HI] [--ctx N] [--unknown-only]"""
import argparse, os, re, struct, sys
import numpy as np, capstone
sys.path.insert(0, os.path.abspath("tools"))
import arm64_re

ap = argparse.ArgumentParser()
ap.add_argument("--off", default="0x290")
ap.add_argument("--lo", default="0")
ap.add_argument("--hi", default="0xafe320")
ap.add_argument("--ctx", type=int, default=0)
ap.add_argument("--unknown-only", action="store_true")
a = ap.parse_args()
im = arm64_re.Image("extract/exefs_update/main")
im.load()
OFF = arm64_re.num(a.off)
lo, hi = arm64_re.num(a.lo), arm64_re.num(a.hi)
w, pc = im.w, im.pc
enc = 0xB9000000 | ((OFF >> 2) << 10)
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
cache = {}


def func_ins(f):
    if f not in cache:
        k = int(np.searchsorted(im.func_starts, f, side="right")) - 1
        end = int(im.func_starts[k + 1]) if k + 1 < len(im.func_starts) else im.tsize
        cache[f] = list(md.disasm(im.flat[f:end], f))
    return cache[f]


def text(ins, j):
    y = ins[j]
    return "%s %s" % (y.mnemonic, y.op_str)


def decode(ins, j, reg, depth=0, why=None):
    """value of register `reg` before instruction j: ('x', int) | ('f', float) | ('?', None); `why` collects the defining text"""
    kind = "x" if reg[0] in "xw" else "s"
    for k in range(j - 1, max(0, j - 80), -1):
        t = text(ins, k)
        m = re.match(r"^movz? ([xw])%s, #(0x[0-9a-f]+|\d+)(?:, lsl #(\d+))?$" % reg[1:], t)
        if m and kind == "x":
            v = int(m.group(2), 0) << (int(m.group(3)) if m.group(3) else 0)
            for q in range(k + 1, j):
                m2 = re.match(r"^movk ([xw])%s, #(0x[0-9a-f]+|\d+)(?:, lsl #(\d+))?$" % reg[1:], text(ins, q))
                if m2:
                    sh = int(m2.group(3)) if m2.group(3) else 0
                    vv = int(m2.group(2), 0) << sh
                    v = (v & ~(0xFFFF << sh)) | vv
            if why is not None:
                why.append("main+0x%x %s" % (ins[k].address, t))
            return ("x", v & (0xFFFFFFFFFFFFFFFF if m.group(1) == "x" else 0xFFFFFFFF))
        if kind == "s":
            m = re.match(r"^fmov %s, #(-?[\d.]+)$" % reg, t)
            if m:
                if why is not None:
                    why.append("main+0x%x %s" % (ins[k].address, t))
                return ("f", float(m.group(1)))
            m = re.match(r"^ldr %s, \[x(\d+), #(0x[0-9a-f]+|\d+)\]$" % reg, t)
            if m:
                pg = decode(ins, k, "x" + m.group(1), depth + 1)
                if pg[0] == "x":
                    off = pg[1] + int(m.group(2), 0)
                    if 0 <= off + 4 <= len(im.flat):
                        if why is not None:
                            why.append("main+0x%x %s" % (ins[k].address, t))
                        return ("f", struct.unpack_from("<f", im.flat, off)[0])
            m = re.match(r"^fmov %s, w(\d+)$" % reg, t)
            if m:
                r = decode(ins, k, "w" + m.group(1), depth + 1, why)
                return ("i", r[1]) if r[0] == "x" else ("?", None)
            m = re.match(r"^scvtf %s, w(\d+)$" % reg, t)
            if m:
                r = decode(ins, k, "w" + m.group(1), depth + 1, why)
                return ("i", r[1]) if r[0] == "x" else ("?", None)
        else:
            m = re.match(r"^(adrp|adr) %s, #(0x[0-9a-f]+|\d+)$" % reg, t)
            if m:
                return ("x", int(m.group(2), 0))
            m = re.match(r"^mov %s, ([xw]\d+)$" % reg, t)
            if m and depth < 4:
                r = decode(ins, k, m.group(1), depth + 1, why)
                return r
            if why is not None and not re.match(r"^(str|stp|stur|b|cb|tb)", t.split()[0]):
                why.append("main+0x%x %s" % (ins[k].address, t))
                return ("?", None)
    return ("?", None)


idx = np.nonzero((w & 0xFFFFFC00) == (enc & 0xFFFFFC00))[0]
rows = []
for i in idx:
    rd, rn = int(w[i] & 31), int((w[i] >> 5) & 31)
    ad = int(pc[i])
    if not lo <= ad < hi:
        continue
    f = int(im.func(ad)[0])
    ins = func_ins(f)
    j = next((q for q, y in enumerate(ins) if y.address == ad), None)
    val, why = None, []
    if j is not None:
        r = decode(ins, j, "w%d" % rd, 0, why)
        if r[0] == "x":
            val = "int %d (0x%x)" % (r[1], r[1]) if r[1] < 256 else "int 0x%x" % r[1]
        elif r[0] == "i":
            val = "int %d (converted from w)" % r[1]
        elif r[0] == "f":
            val = "float %g" % r[1]
        else:
            val = "?"
    rows.append((ad, f, rn, val, why))
for ad, f, rn, val, why in rows:
    if a.unknown_only and val != "?":
        continue
    print("main+0x%-7x in main+0x%-7x  [x%d+0x%x] <- %s" % (ad, f, rn, OFF, val))
    if a.ctx and val == "?":
        for t in why[:a.ctx]:
            print("        %s" % t)
print("%d stores; values: %s" % (len(rows), ", ".join("%s x%d" % kv for kv in sorted(
    ((v, sum(1 for r in rows if r[3] == v)) for v in set(r[3] for r in rows)), key=lambda kv: -kv[1]))))
