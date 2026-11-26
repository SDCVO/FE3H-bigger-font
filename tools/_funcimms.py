import sys, os, collections
import numpy as np
sys.path.insert(0, os.path.abspath("tools"))
import arm64_re
im = arm64_re.Image("extract/exefs_update/main"); im.load()
w = im.w; n = len(w)
starts = im.func_starts.tolist()
fs_idx = np.searchsorted(np.array(starts), im.pc[:-1] if False else im.pc, side="right") - 1
mov = (((w & 0x7F800000) == 0x52800000) | ((w & 0x7F800000) == 0xD2800000)) & (((w >> 21) & 3) == 0)
cmp_ = (w & 0x3B000000) == 0x34000000
imm = np.where(mov, (w >> 5) & 0xFFFF, (w >> 10) & 0xFFF).astype(np.int64)
sel = np.nonzero(mov | cmp_)[0]
by = collections.defaultdict(set)
for i in sel.tolist():
    by[fs_idx[i]].add(int(imm[i]))
sets = [s.strip() for s in sys.argv[1:]]
for s in sets:
    want = set(int(x, 0) for x in s.split(","))
    hit = [k for k, v in by.items() if want <= v]
    print("functions with all of %s: %d" % (sorted(want), len(hit)))
    for k in hit[:40]:
        a = starts[k]
        fe = starts[k + 1] if k + 1 < len(starts) else im.tsize
        print("    main+0x%x  (%d bytes, %d callers)" % (a, fe - a, int((im.calls[1] == a).sum())))
