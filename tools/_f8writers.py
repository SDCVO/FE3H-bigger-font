"""Where the begin-text routine's callers set the window's font-size field (0xF8), with what value.

For every function that calls the begin-text routine, list the stores to [reg, #0xF8] and where the stored float comes from
(a constant in the instruction, a float constant in the module's data, a function argument, or elsewhere)."""
import sys, os, re, collections, struct
import numpy as np, capstone
sys.path.insert(0, os.path.abspath("tools"))
import arm64_re
im = arm64_re.Image("extract/exefs_update/main"); im.load()
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM); md.detail = True
BEGIN = int(sys.argv[1], 0)
FIELD = int(sys.argv[2], 0)
src, dst = im.calls
callers = sorted(set(int(im.func(int(s))[0]) for s in src[dst == BEGIN].tolist()))
starts = im.func_starts.tolist()
f32 = lambda v: struct.unpack("<f", struct.pack("<I", v & 0xFFFFFFFF))[0]
rows = collections.defaultdict(list)
for f in callers:
    k = int(np.searchsorted(im.func_starts, f, side="right")) - 1
    end = starts[k + 1] if k + 1 < len(starts) else im.tsize
    ins = list(md.disasm(im.flat[f:end], f))
    for i, x in enumerate(ins):
        m = re.search(r"\[(x\d+), #0x%x\]$" % FIELD, x.op_str)
        if not (m and x.mnemonic in ("str", "stur", "stp")):
            continue
        regs = [o.strip() for o in x.op_str.split(", ")[:2 if x.mnemonic == "stp" else 1]]
        desc = "?"
        if regs[0][0] == "s":          # a float store: trace the register back a few instructions
            r = regs[0]
            for y in reversed(ins[max(0, i - 12):i]):
                o = [q.strip() for q in y.op_str.split(", ")]
                if o[0] == r:
                    if y.mnemonic == "fmov" and "#" in y.op_str:
                        desc = "const %g (fmov)" % float(o[1][1:])
                    elif y.mnemonic == "fmul":
                        desc = "product %s" % y.op_str
                    elif y.mnemonic == "ldr":
                        at = y.operands[-1].mem.disp if y.operands[-1].type == capstone.arm64.ARM64_OP_MEM else (y.operands[-1].imm if y.operands[-1].type == capstone.arm64.ARM64_OP_IMM else None)
                        page = None
                        for z in reversed(ins[max(0, i - 12):i]):
                            if z.mnemonic == "adrp" and z.op_str.split(", ")[0] == o[-1].split("[")[1]:
                                page = z.operands[1].imm
                        if page is not None and at is not None:
                            desc = "data %s = %s" % ("main+0x%x" % (page + at), im.peek(page + at)[:60])
                        elif y.operands[-1].type == capstone.arm64.ARM64_OP_IMM:
                            desc = "literal = %s" % im.peek(y.operands[-1].imm)[:60]
                        else:
                            desc = "load %s" % y.op_str
                    else:
                        desc = "%s %s" % (y.mnemonic, y.op_str)
                    break
        elif regs[0][0] in "wx":
            r = regs[0]
            for y in reversed(ins[max(0, i - 6):i]):
                o = [q.strip() for q in y.op_str.split(", ")]
                if o[0] == r:
                    if y.mnemonic in ("movz", "mov", "movn") and "#" in o[1]:
                        v = int(o[1][1:].split(",")[0], 0)
                        desc = "const %g (0x%x as bits)" % (f32(v), v)
                    elif y.mnemonic == "fmov" and o[0][0] == "w":
                        desc = "from float %s" % o[1]
                    elif y.mnemonic == "ldr":
                        desc = "load %s" % y.op_str
                    else:
                        desc = "%s %s" % (y.mnemonic, y.op_str)
                    break
        rows[f].append((x.address, x.mnemonic + " " + x.op_str, desc))
print("%d functions call main+0x%x; %d of them store to +0x%x" % (len(callers), BEGIN, len(rows), FIELD))
vals = collections.Counter(d for r in rows.values() for _, _, d in r)
for d, c in vals.most_common(40):
    print("   %3d x  %s" % (c, d))
