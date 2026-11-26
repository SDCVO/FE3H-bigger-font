"""Every store of a constant to [x+0x290] (the label window's integer font size) in an address range, with the function.
   py -I _labelsize.py LO HI"""
import sys, os
import numpy as np
sys.path.insert(0, os.path.abspath("tools"))
import arm64_re
im = arm64_re.Image("extract/exefs_update/main")
im.load()
lo, hi = arm64_re.num(sys.argv[1]), arm64_re.num(sys.argv[2])
w, pc = im.w, im.pc
enc = 0xB9000000 | ((0x290 >> 2) << 10)
idx = np.nonzero((w & 0xFFFFFC00) == (enc & 0xFFFFFC00))[0]
rows = []
for i in idx:
    rd, rn = int(w[i] & 31), int((w[i] >> 5) & 31)
    a = int(pc[i])
    if not lo <= a < hi:
        continue
    val = None
    for k in range(i - 1, max(0, i - 60), -1):
        if int(w[k] & 31) == rd and (w[k] & 0xFFE00000) == 0x52800000:  # movz w, #imm (hw = 0)
            val = int((w[k] >> 5) & 0xFFFF)
            break
        if int(w[k] & 31) == rd and int((w[k] >> 5) & 31) == rd and (w[k] & 0xFF800000) == 0x11000000:  # add wRd, wRd, #imm
            pass
    rows.append((a, int(im.func(a)[0]), rn, val))
for a, f, rn, val in rows:
    print("main+0x%-7x in main+0x%-7x  [x%d+0x290] <- %s" % (a, f, rn, hex(val) if val is not None else "(not a plain movz)"))
print("%d stores" % len(rows))
