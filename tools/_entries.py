"""For every call of the layout-loading routine (main+0x3873a0 by default): the archive entry number it is asked for, with
the functions that call that routine afterwards (they use the loaded layout).
   py -I _entries.py"""
import sys, os, re
import numpy as np, capstone
sys.path.insert(0, os.path.abspath("tools"))
import arm64_re

im = arm64_re.Image("extract/exefs_update/main")
im.load()
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
target = 0x3873a0
src, dst = im.calls
sites = sorted(set(int(s) for s in src[dst == target].tolist()))
rows = {}
for s in sites:
    f = int(im.func(s)[0])
    k = int(np.searchsorted(im.func_starts, f, side="right")) - 1
    end = int(im.func_starts[k + 1]) if k + 1 < len(im.func_starts) else im.tsize
    ins = list(md.disasm(im.flat[f:end], f))
    i = next((j for j, x in enumerate(ins) if x.address == s), None)
    if i is None:
        continue
    entry = None
    # the argument is the address of an int: usually a stack slot
    for j in range(i - 1, max(0, i - 8), -1):
        m = re.match(r"^add x1, sp, #(0x[0-9a-f]+|\d+)$", "%s %s" % (ins[j].mnemonic, ins[j].op_str))
        if m:
            slot = int(m.group(1), 0)
            for q in range(j - 1, max(0, j - 400), -1):
                t = "%s %s" % (ins[q].mnemonic, ins[q].op_str)
                mm = re.match(r"^str w(\d+), \[sp, #(0x[0-9a-f]+|\d+)\]$", t)
                if mm and int(mm.group(2), 0) == slot:
                    reg = mm.group(1)
                    for r in range(q - 1, max(0, q - 60), -1):
                        m3 = re.match(r"^mov w%s, #(0x[0-9a-f]+|\d+)$" % reg, "%s %s" % (ins[r].mnemonic, ins[r].op_str))
                        if m3:
                            entry = int(m3.group(1), 0)
                            break
                    break
            break
        m = re.match(r"^mov x1, x(\d+)$", "%s %s" % (ins[j].mnemonic, ins[j].op_str))
        if m:
            entry = "in register x%s" % m.group(1)
            break
    rows.setdefault(entry, set()).add(f)
for e in sorted(rows, key=lambda v: (v is None, isinstance(v, str), v)):
    fs = sorted(rows[e])
    print("entry %s: %d call sites in: %s" % (e if e is not None else "?", sum(1 for s in sites if int(im.func(s)[0]) in fs), " ".join("%x" % f for f in fs[:30])))
