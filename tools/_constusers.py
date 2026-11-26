"""Which code reads given float constants of the module's data: for each constant address, the instructions that load it
(adrp + ldr / ldur / add within 40 bytes) and the functions they are in.
   py -I _constusers.py ADDR [ADDR ...]        (addresses as main+0x...; prints the float held there)"""
import collections
import re
import struct
import sys
import os

import capstone

sys.path.insert(0, os.path.abspath("tools"))
import arm64_re  # noqa: E402

im = arm64_re.Image("extract/exefs_update/main")
im.load()
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
consts = [arm64_re.num(a) for a in sys.argv[1:]]
ins, p = [], 0
while p < im.tsize:  # capstone stops at the first word it cannot decode: skip it and go on
    part = list(md.disasm(bytes(im.flat[p:im.tsize]), p))
    if not part:
        p += 4
        continue
    ins.extend(part)
    p = part[-1].address + 4
pages, hits = {}, collections.defaultdict(list)
for y in ins:
    m = re.match(r"^adrp x(\d+), #(0x[0-9a-f]+|\d+)$", "%s %s" % (y.mnemonic, y.op_str))
    if m:  # capstone prints the resolved page
        pages[int(m.group(1))] = (y.address, int(m.group(2), 0))
        continue
    if y.mnemonic not in ("ldr", "ldur", "add"):
        continue
    ops = [t.rstrip("!") for t in y.op_str.replace("[", " ").replace("]", " ").replace(",", " ").split()]
    if len(ops) == 3 and ops[1].startswith("x") and ops[2].startswith("#"):
        base = int(ops[1][1:])
        try:
            off = int(ops[2][1:], 0)
        except ValueError:
            continue
        if base in pages and 0 < y.address - pages[base][0] <= 40:
            addr = pages[base][1] + off
            if addr in consts:
                hits[addr].append((y.address, "%s %s" % (y.mnemonic, y.op_str)))
for a in consts:
    hs = hits.get(a, [])
    fs = sorted(set(int(im.func(h[0])[0]) for h in hs))
    print("main+%x (float %g): %d reference(s) in %d function(s): %s" % (
        a, struct.unpack_from("<f", im.flat, a)[0], len(hs), len(fs), " ".join("main+%x" % f for f in fs)))
    for h in hs:
        print("      main+0x%-7x in main+0x%-7x %s" % (h[0], int(im.func(h[0])[0]), h[1]))
