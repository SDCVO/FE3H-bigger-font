"""The instructions leading up to each call of a function: what its callers pass.   py -I _callsites.py FUNC [--before N] [--limit N] [--only FUNC]"""
import sys, os, re, argparse
import numpy as np, capstone
sys.path.insert(0, os.path.abspath("tools"))
import arm64_re
ap = argparse.ArgumentParser(); ap.add_argument("func"); ap.add_argument("--before", type=int, default=9); ap.add_argument("--limit", type=int, default=12); ap.add_argument("--only")
a = ap.parse_args()
im = arm64_re.Image("extract/exefs_update/main"); im.load()
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM); md.detail = True
target = arm64_re.num(a.func)
src, dst = im.calls
sites = sorted(set((int(s), int(im.func(int(s))[0])) for s in src[dst == target].tolist()))
print("%d call sites in %d functions" % (len(sites), len(set(f for _, f in sites))))
shown = 0
for s, f in sites:
    if a.only and f != arm64_re.num(a.only):
        continue
    k = int(np.searchsorted(im.func_starts, f, side="right")) - 1
    end = int(im.func_starts[k + 1]) if k + 1 < len(im.func_starts) else im.tsize
    ins = list(md.disasm(im.flat[f:end], f))
    i = next((j for j, x in enumerate(ins) if x.address == s), None)
    if i is None:
        continue
    print("---- call at main+0x%x in function main+0x%x (size %d)" % (s, f, end - f))
    for y in ins[max(0, i - a.before):i + 1]:
        note = ""
        for _, at, kind, size in im.refs_in(y.address, y.address + 4):
            if kind == 2:
                note = "  ; = %s" % im.peek(at)[:60]
            elif kind == 1:
                note = "  ; & %s %s" % ("main+0x%x" % at, im.peek(at)[:50])
        print("     %-14s %-8s %s%s" % ("main+0x%x" % y.address, y.mnemonic, y.op_str, note))
    shown += 1
    if shown >= a.limit:
        break
