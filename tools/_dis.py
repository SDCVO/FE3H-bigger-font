"""Compact annotated disassembly of a function range, decoding float constants hidden in integer instructions.
   py -I _dis.py LO [HI] [--grep REGEX]"""
import sys, os, re, struct, argparse
import numpy as np, capstone
sys.path.insert(0, os.path.abspath("tools"))
import arm64_re
ap = argparse.ArgumentParser(); ap.add_argument("lo"); ap.add_argument("hi"); ap.add_argument("--grep"); ap.add_argument("--ctx", type=int, default=0)
a = ap.parse_args()
im = arm64_re.Image("extract/exefs_update/main"); im.load()
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
lo, hi = arm64_re.num(a.lo), arm64_re.num(a.hi)
ins = list(md.disasm(im.flat[lo:hi], lo))
def fl(v):
    try:
        return struct.unpack("<f", struct.pack("<I", v & 0xFFFFFFFF))[0]
    except Exception:
        return None
lines = []
for y in ins:
    note = ""
    m = re.match(r"(movz|mov|movn|movk)\s+x\d+, #(0x[0-9a-f]+|\d+)(?:, lsl #(\d+))?$", "%s %s" % (y.mnemonic, y.op_str))
    if m:
        v = int(m.group(2), 0) << (int(m.group(3)) if m.group(3) else 0)
        lo32, hi32 = fl(v), fl(v >> 32)
        parts = []
        if lo32 is not None and 1e-3 < abs(lo32) < 1e6:
            parts.append("low=%g" % lo32)
        if hi32 is not None and 1e-3 < abs(hi32) < 1e6:
            parts.append("high=%g" % hi32)
        if parts:
            note = " ; as float bits: " + ", ".join(parts)
    m2 = re.match(r"(fmov|fcmp)\s+s\d+, #([\d.e+-]+)$", "%s %s" % (y.mnemonic, y.op_str))
    if note == "" and m2 and float(m2.group(2)) not in (0.0, 1.0):
        note = ""
    for _, at, kind, size in im.refs_in(y.address, y.address + 4):
        if kind == 2:
            note += " ; = %s" % im.peek(at)[:90]
        elif kind == 1:
            note += " ; & main+0x%x %s" % (at, im.peek(at)[:40])
    if y.mnemonic == "bl":
        note += " ; call main+0x%x (size %d)" % (y.operands[0].imm if False else int(y.op_str[1:], 16), 0)
    lines.append(("main+0x%x" % y.address, "%s %s" % (y.mnemonic, y.op_str), note))
rx = re.compile(a.grep) if a.grep else None
keep = set()
for i, (addr, text, note) in enumerate(lines):
    if rx is None or rx.search(text + note):
        for j in range(max(0, i - a.ctx), min(len(lines), i + a.ctx + 1)):
            keep.add(j)
for i in sorted(keep):
    print("  %-14s %s%s" % (lines[i][0], lines[i][1], lines[i][2]))
