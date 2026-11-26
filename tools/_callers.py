"""The functions that call a function, each once, with the number of call sites.   py -I _callers.py FUNC [FUNC ...]"""
import sys, os
import numpy as np
sys.path.insert(0, os.path.abspath("tools"))
import arm64_re

im = arm64_re.Image("extract/exefs_update/main")
im.load()
src, dst = im.calls
for name in sys.argv[1:]:
    t = arm64_re.num(name)
    fs = [int(im.func(int(s))[0]) for s in src[dst == t].tolist()]
    order = sorted(set(fs))
    counts = {f: fs.count(f) for f in order}
    print("%s <- %d sites in %d functions: %s" % (name, len(fs), len(order), " ".join("%x%s" % (f, "" if counts[f] == 1 else "x%d" % counts[f]) for f in order)))
