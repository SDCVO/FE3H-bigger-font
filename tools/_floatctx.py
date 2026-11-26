import sys, os
import numpy as np
sys.path.insert(0, os.path.abspath("tools"))
import arm64_re
im = arm64_re.Image("extract/exefs_update/main"); im.load()
f = np.frombuffer(im.flat[:len(im.flat) // 4 * 4], dtype="<f4")
u = np.frombuffer(im.flat[:len(im.flat) // 4 * 4], dtype="<u4")
def fmt(x):
    return "%g" % x if (x == 0 or 1e-6 < abs(x) < 1e7) else "?"
for v in [float(a) for a in sys.argv[1:]]:
    for i in np.nonzero(f == v)[0].tolist():
        refs = im.xrefs(i * 4, i * 4 + 4)
        funcs = sorted(set(im.func(r[0])[0] for r in refs))
        print("%g at main+0x%x (%s): %d references %s" % (v, i * 4, im.where(i * 4), len(refs), " ".join("0x%x" % x for x in funcs[:8])))
        print("      f32: %s" % " ".join(fmt(float(x)) for x in f[i - 6:i + 7]))
        print("      u32: %s" % " ".join(str(int(x)) if int(x) < 100000 else "." for x in u[i - 6:i + 7]))
