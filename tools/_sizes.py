"""For every call of the generic text-size routine main+0x389a10(text, font, &{w, h}, colour, ...): the pair of floats passed.
   py -I _sizes.py [--all]

The third argument is the address of two floats. The script finds the last store to that address (64-bit, 8-byte register
pair, or two 32-bit stores) and decodes the stored registers: integer constants (mov/movk), fmov immediates, a float read
from the module's data (adrp + ldr) or a register-to-register copy."""
import sys, os, re, struct, argparse
import numpy as np, capstone
sys.path.insert(0, os.path.abspath("tools"))
import arm64_re

ap = argparse.ArgumentParser()
ap.add_argument("--all", action="store_true")
a = ap.parse_args()
im = arm64_re.Image("extract/exefs_update/main")
im.load()
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
target = 0x389a10
src, dst = im.calls
sites = sorted(set(int(s) for s in src[dst == target].tolist()))
f32 = lambda v: struct.unpack("<f", struct.pack("<I", v & 0xFFFFFFFF))[0]
fmov_vals = {}


def text(ins, j):
    y = ins[j]
    return "%s %s" % (y.mnemonic, y.op_str), y.address


def decode(ins, j, reg, depth=0):
    """value of register `reg` before instruction j: ('f', float) | ('?', None)"""
    kind = "x" if reg[0] in "xw" else "s"
    for k in range(j - 1, max(0, j - 40), -1):
        t, ad = text(ins, k)
        m = re.match(r"^movz? ([xw])%s, #(0x[0-9a-f]+|\d+)(?:, lsl #(\d+))?$" % reg[1:], t)
        if m and kind == "x" and depth < 3:
            v = int(m.group(2), 0) << (int(m.group(3)) if m.group(3) else 0)
            for q in range(k + 1, j):
                t2, _ = text(ins, q)
                m2 = re.match(r"^movk ([xw])%s, #(0x[0-9a-f]+|\d+)(?:, lsl #(\d+))?$" % reg[1:], t2)
                if m2:
                    sh = int(m2.group(3)) if m2.group(3) else 0
                    vv = int(m2.group(2), 0) << sh
                    if m2.group(1) == "x":
                        v = (v & ~(0xFFFF << sh)) | vv
                    else:
                        v = (v & 0xFFFFFFFF & ~(0xFFFF << sh)) | vv
            return ("x", v & (0xFFFFFFFFFFFFFFFF if m.group(1) == "x" else 0xFFFFFFFF))
        if kind == "s":
            m = re.match(r"^fmov %s, #(-?[\d.]+)$" % reg, t)
            if m:
                return ("f", float(m.group(1)))
            m = re.match(r"^ldr %s, \[x(\d+), #(0x[0-9a-f]+|\d+)\]$" % reg, t)
            if m:
                pg = decode(ins, k, "x" + m.group(1), depth + 1)
                if pg[0] == "x":
                    off = pg[1] + int(m.group(2), 0)
                    if 0 <= off + 4 <= len(im.flat):
                        return ("f", struct.unpack_from("<f", im.flat, off)[0])
            m = re.match(r"^fmov %s, w(\d+)$" % reg, t)
            if m:
                r = decode(ins, k, "w" + m.group(1), depth + 1)
                return ("i", r[1]) if r[0] == "x" else ("?", None)
        else:
            m = re.match(r"^(adrp|adr) %s, #(0x[0-9a-f]+|\d+)$" % reg, t)
            if m:
                return ("x", int(m.group(2), 0))
            m = re.match(r"^mov %s, ([xw]\d+)$" % reg, t)
            if m and depth < 4:
                return decode(ins, k, m.group(1), depth + 1)
    return ("?", None)


shown = 0
for s in sites:
    f = int(im.func(s)[0])
    k = int(np.searchsorted(im.func_starts, f, side="right")) - 1
    end = int(im.func_starts[k + 1]) if k + 1 < len(im.func_starts) else im.tsize
    ins = list(md.disasm(im.flat[f:end], f))
    i = next((j for j, x in enumerate(ins) if x.address == s), None)
    if i is None:
        continue
    colour = None
    for j in range(i - 1, max(0, i - 16), -1):
        t, _ = text(ins, j)
        m = re.match(r"^mov w3, #(0x[0-9a-f]+|\d+)$", t)
        if m:
            colour = int(m.group(1), 0)
            break
    note = "size from registers"
    for j in range(i - 1, max(0, i - 60), -1):
        t, _ = text(ins, j)
        m = re.match(r"^(add|sub) x2, (sp|x29), #(0x[0-9a-f]+|\d+)$", t)
        if m:
            base, K = m.group(2), int(m.group(3), 0) * (1 if m.group(1) == "add" else -1)
            parts = {}
            for q in range(i - 1, -1, -1):  # the latest store to that address before the call
                t2, ad = text(ins, q)
                m2 = re.match(r"^stu?r (x\d+), \[(sp|x29), (#?-?0x[0-9a-f]+|#?-?\d+)\]$", t2)
                if m2 and m2.group(2) == base and int(m2.group(3).lstrip("#"), 0) == K:
                    r = decode(ins, q, m2.group(1))
                    if r[0] == "x":
                        parts = {0: f32(r[1]), 4: f32(r[1] >> 32)}
                        break
                m2 = re.match(r"^stu?r ([sdw]\d+), \[(sp|x29), (#?-?0x[0-9a-f]+|#?-?\d+)\]$", t2)
                if m2 and m2.group(2) == base:
                    off = int(m2.group(3).lstrip("#"), 0)
                    if off in (K, K + 4):
                        r = decode(ins, q, m2.group(1))
                        if r[0] in ("f", "x", "i"):
                            parts[off - K] = f32(r[1]) if r[0] != "f" else r[1]
                        else:
                            parts[off - K] = None
            if parts and all(v is not None for v in parts.values()) and set(parts) in ({0, 4}, {0}, {4}):
                note = "size pair {%g, %g}" % (parts.get(0, float("nan")), parts.get(4, float("nan")))
                break
            if parts:
                note = "size from registers (stack)"
                break
        if re.match(r"^(mov|add) x2, x\d+", t):
            m = re.match(r"^add x2, (x\d+), #(0x[0-9a-f]+|\d+)$", t)
            note = "size in a struct at %s" % (("+0x%x" % int(m.group(2), 0)) if m else "x2")
            break
    if note.startswith("size pair") or a.all:
        print("main+0x%-7x in main+0x%-7x colour %-5s %s" % (s, f, ("0x%x" % colour) if colour is not None else "-", note))
        shown += 1
print("%d sites shown of %d" % (shown, len(sites)))
