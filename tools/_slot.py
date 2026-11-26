"""Which functions load a global pointer slot (adrp + ldr [page, #offset]) and what the slot points to.
   py -I _slot.py ADDR [ADDR ...]          (slots; prints what they hold after relocation and the functions that load them)
   py -I _slot.py --strings REGEX          (every relocated slot whose value is a string matching the regex)"""
import sys, os, re, struct, argparse
import numpy as np, capstone
sys.path.insert(0, os.path.abspath("tools"))
import arm64_re

ap = argparse.ArgumentParser()
ap.add_argument("addrs", nargs="*")
ap.add_argument("--strings")
a = ap.parse_args()
im = arm64_re.Image("extract/exefs_update/main")
im.load()
im.relocate()
rel = im.rel

# every adrp + ldr/str [xn, #imm] pair in the program: (data address, instruction address)
w, pc = im.w, im.pc
adrp = (w & 0x9F000000) == 0x90000000
immlo = (w >> 29) & 3
immhi = (w >> 5) & 0x7FFFF
imm = (immhi << 2) | immlo
imm = np.where(imm & (1 << 20), imm - (1 << 21), imm)
page = (pc & ~0xFFF) + (imm << 12)
pairs = {}
for i in np.nonzero(adrp)[0]:
    rd = int(w[i] & 31)
    for k in range(1, 8):
        if i + k >= len(w):
            break
        x = int(w[i + k])
        if (x & 0xFFC00000) == 0xF9400000 and (x >> 5) & 31 == rd:
            pairs.setdefault(int(page[i]) + ((x >> 10) & 0xFFF) * 8, []).append(int(pc[i]))
            break
        if (x & 0x9F000000) == 0x90000000:
            break


def what(v):
    if 0 < v < im.tsize:
        return "code main+0x%x (function main+0x%x)" % (v, int(im.func(v)[0]))
    if 0xaff000 <= v < len(rel):
        s = rel[v:v + 64].split(b"\0")[0]
        if len(s) >= 2 and all(32 <= c < 127 for c in s):
            return repr(s.decode())
    return "main+0x%x" % v


def show(slot):
    v = im.ptr(slot)
    users = sorted(set(int(im.func(p)[0]) for p in pairs.get(slot, [])))
    print("slot main+0x%x holds 0x%x = %s" % (slot, v, what(v)))
    print("     loaded by %d functions: %s" % (len(users), " ".join("%x" % f for f in users[:40])))


if a.strings:
    rx = re.compile(a.strings)
    data0 = next(s[2] for s in im.segs if s[0] == "data")
    n = 0
    for slot in range(data0, len(rel) - 7, 8):
        v = im.ptr(slot)
        if not 0xaff000 <= v < data0:
            continue
        s = rel[v:v + 80].split(b"\0")[0]
        if len(s) >= 3 and all(32 <= c < 127 for c in s) and rx.search(s.decode()):
            show(slot)
            n += 1
    print("%d slots" % n)
else:
    for s in a.addrs:
        show(arm64_re.num(s))
