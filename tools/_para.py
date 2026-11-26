"""Every call of the paragraph routine main+0x38dc40(text, string, &rectSetName, count, flag, ...): the rect-set name, and
the size pair and colour of the nearest preceding call of the size routine main+0x389a10.
   py -I _para.py [--ctx N]"""
import sys, os, re, struct, argparse
import numpy as np, capstone
sys.path.insert(0, os.path.abspath("tools"))
import arm64_re

ap = argparse.ArgumentParser()
ap.add_argument("--ctx", type=int, default=70)
a = ap.parse_args()
im = arm64_re.Image("extract/exefs_update/main")
im.load()
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
src, dst = im.calls
sites = sorted(set(int(s) for s in src[dst == 0x38dc40].tolist()))
f32 = lambda v: struct.unpack("<f", struct.pack("<I", v & 0xFFFFFFFF))[0]


def text(ins, j):
    y = ins[j]
    return "%s %s" % (y.mnemonic, y.op_str), y


def regconst(ins, j, reg, back=14):
    """value of `reg` at instruction index j, from mov/movk within `back` instructions (None if unknown)"""
    val = 0
    seen = False
    for k in range(max(0, j - back), j + 1):
        t, _ = text(ins, k)
        m = re.match(r"^mov (x|w)%s, #(0x[0-9a-f]+|\d+)$" % reg, t)
        if m:
            val = int(m.group(2), 0)
            seen = True
            if m.group(1) == "w":
                val &= 0xFFFFFFFF
        m = re.match(r"^movk (x|w)%s, #(0x[0-9a-f]+|\d+)(?:, lsl #(\d+))?$" % reg, t)
        if m and seen:
            sh = int(m.group(3)) if m.group(3) else 0
            v = int(m.group(2), 0) << sh
            if m.group(1) == "x":
                val = (val & ~(0xFFFF << sh)) | v
            else:
                val = (val & ~(0xFFFF << sh)) | v
    return val if seen else None


def strpage(ins, j, reg, off):
    """the string at adrp reg + off, where instruction j is the adrp"""
    t, _ = text(ins, j)
    m = re.match(r"^adrp %s, #(0x[0-9a-f]+|\d+)$" % reg, t)
    if not m:
        return "?"
    return im.string_at(int(m.group(1), 0) + off, 48) or "(no string at main+0x%x)" % (int(m.group(1), 0) + off)


for s in sites:
    f = int(im.func(s)[0])
    k = int(np.searchsorted(im.func_starts, f, side="right")) - 1
    end = int(im.func_starts[k + 1]) if k + 1 < len(im.func_starts) else im.tsize
    ins = list(md.disasm(im.flat[f:end], f))
    i = next((j for j, x in enumerate(ins) if x.address == s), None)
    if i is None:
        continue
    name = "?"
    for j in range(i - 1, max(0, i - 8), -1):
        t, _ = text(ins, j)
        m = re.match(r"^add x2, x2, #(0x[0-9a-f]+|\d+)$", t)
        if m:
            name = strpage(ins, j - 1, "x2", int(m.group(1), 0))
            break
        m = re.match(r"^mov x2, x(\d+)$", t)
        if m:
            r = m.group(1)
            for q in range(j - 1, max(0, j - 10), -1):
                t2, _ = text(ins, q)
                m2 = re.match(r"^ldr x%s, \[x\d+, #(0x[0-9a-f]+|\d+)\]$" % r, t2)
                if m2:
                    name = "global slot"
                    break
            break
        if re.match(r"^(sub|add) x2, (sp|x29), ", t):
            name = "(stack)"
            # the copy was made with main+0x5bc620(dst, size, src, n): resolve its source
            for q in range(j - 1, max(0, j - 60), -1):
                t2, _ = text(ins, q)
                if t2.startswith("bl #0x5bc620"):
                    for r in range(q - 1, max(0, q - 6), -1):
                        t3, _ = text(ins, r)
                        m = re.match(r"^add x2, x2, #(0x[0-9a-f]+|\d+)$", t3)
                        if m:
                            name = strpage(ins, r - 1, "x2", int(m.group(1), 0))
                            break
                    break
            break
    size = "?"
    colour = None
    for j in range(i - 1, max(0, i - a.ctx), -1):
        t, _ = text(ins, j)
        if t.startswith("bl #0x389a10"):
            for q in range(j - 1, max(0, j - 12), -1):
                t2, _ = text(ins, q)
                m = re.match(r"^mov w3, #(0x[0-9a-f]+|\d+)$", t2)
                if m and colour is None:
                    colour = int(m.group(1), 0)
                m = re.match(r"^(sub|add) x2, (sp|x29), #(0x[0-9a-f]+|\d+)$", t2)
                if m:
                    K = int(m.group(3), 0)
                    sign = -1 if m.group(1) == "sub" else 1
                    base = m.group(2)
                    # look for a 64-bit store to that slot
                    for r in range(0, q):
                        t3, _ = text(ins, r)
                        m3 = re.match(r"^stur? (x\d+), \[%s, (#?-?0x[0-9a-f]+|#?\d+)\]$" % base, t3)
                        if m3:
                            off = int(m3.group(2).lstrip("#"), 0)
                            if base == "sp":
                                off_eff = off
                            else:
                                off_eff = off
                            if off_eff == sign * K:
                                v = regconst(ins, r - 1, m3.group(1), 10)
                                if v is not None:
                                    size = "{%g, %g}" % (f32(v), f32(v >> 32))
                    if size == "?":
                        size = "from registers"
                    break
                m = re.match(r"^mov x2, x(\d+)$", t2)
                if m:
                    size = "pointer in x%s" % m.group(1)
                    break
            break
        if t.startswith("bl #0x3897a0"):
            size = "(begin text)"
            break
        if t.startswith("bl #0x392fe0"):
            size = "{38, 38}"
            break
    print("call main+0x%-7x in main+0x%-7x  rect set %-28r  size %-14s colour %s" % (s, f, name, size, ("0x%x" % colour) if colour is not None else "-"))
