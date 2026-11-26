"""A small reader for the game's ARM64 program: where the code refers to data, who calls what, and annotated disassembly.

    py -I arm64_re.py --main FILE.nso info
    py -I arm64_re.py --main FILE.nso disasm 0xADDR [--count N]      (several addresses may be given)
    py -I arm64_re.py --main FILE.nso xref 0xADDR [--len N]           (code that takes the address of, loads from or stores to [ADDR, ADDR+N))
    py -I arm64_re.py --main FILE.nso callers 0xADDR [--depth N]
    py -I arm64_re.py --main FILE.nso func 0xADDR [--calls]           (the function around an address)
    py -I arm64_re.py --main FILE.nso strings --grep REGEX [--limit N]
    py -I arm64_re.py --main FILE.nso ptr 0xADDR                       (pointer slots holding this address, and who loads them)
    py -I arm64_re.py --main FILE.nso range 0xLO 0xHI                  (the strings between two addresses)
    py -I arm64_re.py --main FILE.nso floats V [V ...]                (data holding exactly these float32 values, one after the other)
    py -I arm64_re.py --main FILE.nso imm V [--lo ADDR --hi ADDR]     (movz / movk / cmp with this immediate)

Addresses are the module's own (main+0x...), as in Atmosphere cheat files. The index (calls, data references, function starts) is built
once per program and kept in a file beside it.
"""
import argparse
import bisect
import os
import re
import struct
import sys

import capstone
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I leaves the script's folder out of the path
import nso_tools  # noqa: E402


def sext(v, bits):
    return v - (1 << bits) if v & (1 << (bits - 1)) else int(v)


class Image:
    def __init__(self, path):
        d = open(path, "rb").read()
        self.flat, self.segs = nso_tools.flat(d)
        self.build_id = d[0x40:0x50].hex()
        self.t0, self.tsize = next((s[2], s[3]) for s in self.segs if s[0] == "text")
        self.path = path
        self.w = None
        self.cache = os.path.splitext(path)[0] + ".re.npz"

    # ---------------------------------------------------------------- relocations
    def relocate(self):
        """A copy of the image with the module's relative relocations applied, so that pointer tables (vtables, class
        descriptors) read as they will at run time: *self.rel* holds it (without the run-time slide, i.e. as main+0x...).

        The MOD0 header sits at the u32 in the image's word 1: {'MOD0', u32 dynamic, u32 bss start, u32 bss end, ...}; the
        dynamic list is {s64 tag, u64 value} pairs until a zero tag; tag 7 = the relocation table, 8 = its size. Each entry is
        {u64 where, u64 type, s64 value}; type 0x403 writes the value to *where*.
        """
        if getattr(self, "rel", None) is not None:
            return self.rel
        self.rel = bytearray(self.flat)
        mod = struct.unpack_from("<I", self.flat, 4)[0]
        if self.flat[mod:mod + 4] != b"MOD0":
            raise SystemExit("no MOD0 header at main+0x%x" % mod)
        dyn = mod + struct.unpack_from("<I", self.flat, mod + 4)[0]
        table = size = 0
        while True:
            tag, val = struct.unpack_from("<qQ", self.flat, dyn)
            if tag == 0:
                break
            if tag == 7:
                table = val
            elif tag == 8:
                size = val
            dyn += 16
        self.reloc_count = 0
        if size:
            for a, info, val in struct.iter_unpack("<QQq", self.flat[table:table + size]):
                if info == 0x403:
                    struct.pack_into("<Q", self.rel, a, val & 0xFFFFFFFFFFFFFFFF)
                    self.reloc_count += 1
        return self.rel

    def ptr(self, a):
        """The relocated u64 at main+a."""
        return struct.unpack_from("<Q", self.relocate(), a)[0]

    def vtable(self, a, n=32):
        """[function addresses] of the n slots from the vtable at main+a (stops at a slot that is not code)."""
        out = []
        for k in range(n):
            v = self.ptr(a + 8 * k)
            if not 0 < v < self.tsize:
                break
            out.append(v)
        return out

    # ---------------------------------------------------------------- index
    def load(self):
        if self.w is not None:
            return
        self.w = np.frombuffer(self.flat[:(self.tsize & ~3)], dtype="<u4")
        n = len(self.w)
        self.pc = np.arange(n, dtype=np.int64) * 4
        if os.path.exists(self.cache):
            z = np.load(self.cache)
            self.calls, self.func_starts = z["calls"], z["funcs"]
            self.x_at, self.x_ins, self.x_kind, self.x_size = z["x_at"], z["x_ins"], z["x_kind"], z["x_size"]
            self.by_ins = np.argsort(self.x_ins, kind="stable")
            return
        w, pc = self.w, self.pc
        br = {}
        for name, code in (("bl", 0x25), ("b", 0x05)):
            idx = np.nonzero((w >> 26) == code)[0]
            tgt = pc[idx] + np.array([sext(int(v), 26) for v in (w[idx] & 0x3FFFFFF)], dtype=np.int64) * 4
            br[name] = (pc[idx], tgt)
        calls = np.stack(br["bl"])
        pro = ((w & 0xFFC003FF) == 0xA98003FD) | ((w & 0xFFC003FF) == 0xD10003FF) | ((w & 0xFFC003FF) == 0xA9807BFD)
        starts = np.unique(np.concatenate([br["bl"][1], pc[pro]]))
        starts = starts[starts < self.tsize]

        # instruction classes for the data references
        adrp = (w & 0x9F000000) == 0x90000000
        adr = (w & 0x9F000000) == 0x10000000
        alu = (w & 0x1F000000) == 0x11000000  # add / sub, immediate
        memu = ((w & 0x3B000000) == 0x39000000) & ~((w & 0xFFC00000) == 0xF9C00000)  # load / store, unsigned or unscaled offset (not prfm)
        memr = (w & 0x3B200000) == 0x38200000  # load / store, register offset
        pair = ((w & 0x3A000000) == 0x28000000) | ((w & 0x3B000000) == 0x2A000000) | ((w & 0x3B000000) == 0x08000000)
        lit = (w & 0x3B000000) == 0x18000000  # literal load
        stop = ((w >> 26) == 0x05) | (((w >> 26) == 0x25)) | ((w & 0xFFFFFC1F) == 0xD65F0000) | ((w & 0xFFFFFC1F) == 0xD61F0000) \
            | ((w & 0xFFFFFC1F) == 0xD63F0000) | ((w & 0x7E000000) == 0x34000000) | ((w & 0x7E000000) == 0x36000000) | ((w & 0xFF000010) == 0x54000000)
        wl = w.astype(np.int64)
        rd, rn = (w & 31).astype(np.int64), ((w >> 5) & 31).astype(np.int64)
        rt2 = ((w >> 10) & 31).astype(np.int64)
        alu_imm = ((w >> 10) & 0xFFF).astype(np.int64) << (12 * ((w >> 22) & 1)).astype(np.int64)
        alu_sub = ((w >> 30) & 1).astype(bool)
        mem_imm = ((w >> 10) & 0xFFF).astype(np.int64)
        size = np.where(((w >> 22) & 3) == 3, 16, 1 << ((w >> 30) & 3).astype(np.int64))
        is_load = (((w >> 22) & 1) == 1) | (((w >> 22) & 3) == 3)
        unscaled = (w & 0x3B200C00) == 0x38000000
        mem_imm = np.where(unscaled, np.array([sext(int(v), 9) for v in ((w >> 12) & 0x1FF)]), mem_imm)

        x_at, x_ins, x_kind, x_size = [], [], [], []
        for i in np.nonzero(adrp | adr)[0]:
            wi = int(w[i])
            reg, val = int(rd[i]), (int(pc[i]) & ~0xFFF) + (sext(((wi >> 5) & 0x7FFFF) << 2 | ((wi >> 29) & 3), 21) << 12 if adrp[i]
                               else int(pc[i]) + sext(((wi >> 5) & 0x7FFFF) << 2 | ((wi >> 29) & 3), 21))
            is_addr = not adrp[i]
            for j in range(1, 16):
                k = i + j
                if k >= n or stop[k]:
                    break
                wk = int(w[k])
                if (w[k] >> 26) == 0x25:  # a call: x0..x17 do not survive it
                    if reg < 18:
                        break
                    continue
                if alu[k] and rn[k] == reg and not (wk >> 29 & 1):
                    val = val - alu_imm[k] if alu_sub[k] else val + alu_imm[k]
                    reg, is_addr = int(rd[k]), True
                    x_at.append(val), x_ins.append(int(pc[k])), x_kind.append(1), x_size.append(0)
                    continue
                if (memu[k] or memr[k]) and rn[k] == reg:
                    if memr[k]:
                        break  # an indexed access: where it lands is not known here
                    x_at.append(val + int(mem_imm[k])), x_ins.append(int(pc[k])), x_kind.append(2 if is_load[k] else 3), x_size.append(int(size[k]))
                    if rd[k] == reg:
                        break
                    continue
                if lit[k]:
                    x_at.append(int(pc[k]) + sext(int(wk & 0x7FFFF), 19) * 4), x_ins.append(int(pc[k])), x_kind.append(2), x_size.append(8 if wk >> 30 & 1 else 4)
                    continue
                dests = (int(rd[k]), int(rt2[k])) if pair[k] else (int(rd[k]),)
                stores = ((memu[k] or pair[k] or memr[k]) and not is_load[k])
                if not stores and reg in dests:
                    break
        order = np.argsort(np.array(x_at, dtype=np.int64), kind="stable")
        self.x_at = np.array(x_at, dtype=np.int64)[order]
        self.x_ins, self.x_kind, self.x_size = (np.array(v, dtype=np.int64)[order] for v in (x_ins, x_kind, x_size))
        self.by_ins = np.argsort(self.x_ins, kind="stable")
        self.calls, self.func_starts = calls, starts
        np.savez(self.cache, calls=calls, funcs=starts, x_at=self.x_at, x_ins=self.x_ins, x_kind=self.x_kind, x_size=self.x_size)

    # ---------------------------------------------------------------- views
    def is_text(self, a):
        return self.t0 <= a < self.t0 + self.tsize

    def where(self, a):
        return next((s[0] for s in self.segs if s[2] <= a < s[2] + s[3]), "bss")

    def string_at(self, a, maxlen=80):
        if not 0 <= a < len(self.flat):
            return None
        end = a
        while end < len(self.flat) and end - a < maxlen and 32 <= self.flat[end] < 127:
            end += 1
        return self.flat[a:end].decode("ascii") if end - a >= 3 and end < len(self.flat) and self.flat[end] == 0 else None

    def peek(self, a):
        """What sits at a data address: a string, floats, integers."""
        if self.is_text(a):
            return "code"
        if a + 16 > len(self.flat):
            return "outside the module"
        b = self.flat[a:a + 16]
        s = self.string_at(a)
        out = []
        if s:
            out.append('"%s"' % s)
        f = struct.unpack_from("<4f", b)
        if all(x == 0 or 1e-6 < abs(x) < 1e7 for x in f) and any(f):
            out.append("f32 %s" % [round(x, 6) for x in f])
        out.append("u32 %s" % list(struct.unpack_from("<4I", b)))
        return " | ".join(out)

    def func(self, a):
        i = bisect.bisect_right(self.func_starts, a) - 1
        start = int(self.func_starts[i]) if i >= 0 else self.t0
        return start, int(self.func_starts[i + 1]) if i + 1 < len(self.func_starts) else self.t0 + self.tsize

    def xrefs(self, lo, hi):
        """[(instruction, data address, kind, size)] of the references to data addresses in [lo, hi), by data address."""
        i, j = bisect.bisect_left(self.x_at, lo), bisect.bisect_left(self.x_at, hi)
        return sorted(zip(self.x_ins[i:j].tolist(), self.x_at[i:j].tolist(), self.x_kind[i:j].tolist(), self.x_size[i:j].tolist()))

    def refs_in(self, lo, hi):
        """The same for the references made by the instructions in [lo, hi), in code order."""
        xs = self.x_ins[self.by_ins]
        i, j = bisect.bisect_left(xs, lo), bisect.bisect_left(xs, hi)
        k = self.by_ins[i:j]
        return list(zip(self.x_ins[k].tolist(), self.x_at[k].tolist(), self.x_kind[k].tolist(), self.x_size[k].tolist()))

    def disasm(self, start, count, out):
        md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
        md.detail = True  # the operands are read for the notes
        code = self.flat[start:start + count * 4]
        notes = {}
        for ins, at, kind, size in self.xrefs(start, start + count * 4):
            notes[ins] = (at, kind, size)
        calls = dict((int(a), int(b)) for a, b in zip(*self.calls))
        fs, fe = self.func(start)
        out.append("---- function %s..%s (%d bytes); %s is 0x%x into it" % (hx(fs), hx(fe), fe - fs, hx(start), start - fs))
        for ins in md.disasm(code, start):
            note = ""
            a = ins.address
            ops = ins.operands
            if ins.mnemonic in ("adrp", "adr"):
                note = "page/at %s" % hx(int(ops[1].imm))
            elif a in notes:
                at, kind, size = notes[a]
                note = "%s %s%s%s" % ({1: "&", 2: "load", 3: "store"}[kind], hx(at), " (%d bytes)" % size if size else "", " = %s" % self.peek(at) if kind != 3 else "")
            elif ins.mnemonic == "bl":
                note = "call %s%s" % (hx(int(ops[0].imm)), "" if int(ops[0].imm) == fs else " (end of this function)")
            elif ins.mnemonic in ("b", "cbz", "cbnz", "tbz", "tbnz") or ins.mnemonic.startswith("b."):
                note = "to %s" % hx(int(ops[-1].imm)) if ops[-1].type == capstone.arm64.ARM64_OP_IMM else ""
            elif ins.mnemonic in ("ldr", "ldrsw") and len(ops) == 2 and ops[1].type == capstone.arm64.ARM64_OP_IMM:
                note = "literal = %s" % self.peek(int(ops[1].imm))
            else:
                m = re.match(r"(fmov|movz|movk|mov|movn|cmp|fcmp|cmn)\s+([sdw]\d+)(?:\.b\s*\[\d+\])?, #([-+0-9a-fx.e]+)", "%s %s" % (ins.mnemonic, ins.op_str))
                if m:
                    try:
                        v = int(m.group(3), 0) & 0xFFFFFFFF
                        f = struct.unpack("<f", struct.pack("<I", v))[0]
                        note = "= %g" % f if (m.group(2)[0] in "sd" and 1e-6 < abs(f) < 1e6) else ""
                    except ValueError:  # written as a decimal (fmov prints its immediate so)
                        note = ""
            out.append("  %s  %-8s %s%s" % (hx(a), ins.mnemonic, ins.op_str, "    ; " + note if note else ""))


def hx(a):
    return "main+0x%x" % a


def num(s):
    return int(s.replace("main+", ""), 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--main", required=True)
    ap.add_argument("command", choices=["info", "disasm", "xref", "callers", "func", "strings", "ptr", "range", "floats", "imm"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--count", type=int, default=40)
    ap.add_argument("--len", type=int, default=1)
    ap.add_argument("--depth", type=int, default=1)
    ap.add_argument("--calls", action="store_true")
    ap.add_argument("--grep")
    ap.add_argument("--limit", type=int, default=60)
    ap.add_argument("--lo", type=lambda s: int(s, 0))
    ap.add_argument("--hi", type=lambda s: int(s, 0))
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    im = Image(args.main)
    im.load()
    out = []
    if args.command == "info":
        out.append("build id %s; %d functions indexed; %d calls; %d data references; text %s..%s" % (
            im.build_id, len(im.func_starts), len(im.calls[0]), len(im.x_at), hx(im.t0), hx(im.t0 + im.tsize)))
        for s in im.segs:
            out.append("   %-4s at %s, %d bytes" % (s[0], hx(s[2]), s[3]))
    elif args.command == "disasm":
        for a in args.args:
            im.disasm(num(a), args.count, out)
    elif args.command == "xref":
        for a in args.args:
            rs = im.xrefs(num(a), num(a) + args.len)
            out.append("references to %s (+%d): %d" % (hx(num(a)), args.len, len(rs)))
            for ins, at, kind, size in rs[:args.limit]:
                fs, fe = im.func(ins)
                out.append("   %s  %-5s %s %s   in function %s (+0x%x)" % (hx(ins), {1: "&", 2: "load", 3: "store"}[kind], hx(at), "via " + im.peek(at) if kind == 1 else "", hx(fs), ins - fs))
    elif args.command == "callers":
        frontier = [(num(a), 0) for a in args.args]
        seen = set()
        while frontier:
            a, d = frontier.pop(0)
            if (a, d) in seen or d > args.depth:
                continue
            seen.add((a, d))
            for src in im.calls[0][im.calls[1] == a].tolist():
                out.append("%s%s called from %s   (in function %s, +0x%x)" % ("  " * d, hx(a), hx(src), hx(im.func(src)[0]), src - im.func(src)[0]))
                if d < args.depth:
                    frontier.append((im.func(src)[0], d + 1))
    elif args.command == "func":
        for a in args.args:
            fs, fe = im.func(num(a))
            out.append("function %s..%s (%d bytes), %d callers" % (hx(fs), hx(fe), fe - fs, int((im.calls[1] == fs).sum())))
            if args.calls:
                out.append("   data references:")
                for ins, at, kind, size in im.refs_in(fs, fe):
                    if not im.is_text(at):
                        out.append("      %s  %-5s %s  %s" % (hx(ins), {1: "&", 2: "load", 3: "store"}[kind], hx(at), im.peek(at)[:90]))
                out.append("   calls:")
                for src, dst in zip(*im.calls):
                    if fs <= src < fe:
                        out.append("      %s -> %s%s" % (hx(int(src)), hx(int(dst)), "" if im.is_text(int(dst)) else "  (outside the text)"))
    elif args.command == "strings":
        rx = re.compile(args.grep.encode("ascii"), re.I) if args.grep else None
        hits = 0
        for s in im.segs:
            if s[0] == "text":
                continue
            for m in re.finditer(rb"[\x20-\x7e]{4,}", im.flat[s[2]:s[2] + s[3]]):
                if rx is None or rx.search(m.group()):
                    out.append("  %s  %s" % (hx(s[2] + m.start()), m.group().decode("ascii").rstrip("\x00")[:150]))
                    hits += 1
                    if hits >= args.limit:
                        break
            if hits >= args.limit:
                break
    elif args.command == "ptr":  # words in the module that hold this address: a pointer table's slots
        for a in args.args:
            v = num(a)
            q = np.frombuffer(im.flat[:len(im.flat) // 8 * 8], dtype="<u8")
            slots = (np.nonzero(q == v)[0] * 8).tolist()
            out.append("8-byte words equal to %s: %d" % (hx(v), len(slots)))
            for s in slots[:args.limit]:
                refs = im.xrefs(s, s + 1)
                out.append("   slot %s   (%s)   %s" % (hx(s), im.where(s), "; ".join("%s %s" % (hx(i), "in function %s (+0x%x)" % (hx(im.func(i)[0]), i - im.func(i)[0])) for i, _, _, _ in refs[:4])))
    elif args.command == "range":  # the strings between two addresses, in order (multi-line ones, such as shader sources, whole)
        lo, hi = num(args.args[0]), num(args.args[1])
        for m in re.finditer(rb"[\x09\x0a\x0d\x20-\x7e]{3,}\x00", im.flat[lo:hi]):
            out.append("  %s  %s" % (hx(lo + m.start()), m.group()[:-1].decode("ascii").replace("\n", "\\n").replace("\r", "")[:args.limit]))
    elif args.command == "floats":
        want = [float(v) for v in args.args]
        f = np.frombuffer(im.flat[:len(im.flat) // 4 * 4], dtype="<f4")
        hit = np.nonzero(f == want[0])[0]
        for i in hit.tolist():
            vals = [float(v) for v in f[i:i + len(want)]]
            if all(np.float32(a) == np.float32(b) for a, b in zip(vals, want)):
                out.append("  %s  f32 %s   (%s)" % (hx(i * 4), [round(v, 6) for v in vals], im.where(i * 4)))
    elif args.command == "imm":
        v = num(args.args[0])
        w = im.w
        lo, hi = (args.lo or 0) // 4, (args.hi or im.tsize) // 4
        mov = (w & 0x1F800000) == 0x12800000
        cmp_ = (w & 0x3B000000) == 0x34000000  # 32 / 64-bit subs (cmp) with a 12-bit immediate
        mov = (((w & 0x7F800000) == 0x52800000) | ((w & 0x7F800000) == 0xD2800000) | ((w & 0x7F800000) == 0x72800000) | ((w & 0x7F800000) == 0xF2800000))
        sel = (mov & (((w >> 5) & 0xFFFF) == (v & 0xFFFF))) | (cmp_ & (((w >> 10) & 0xFFF) == (v & 0xFFF)))
        for i in np.nonzero(sel[lo:hi])[0].tolist():
            a = (lo + i) * 4
            fs, fe = im.func(a)
            out.append("  %s  word %08x   in function %s (+0x%x)" % (hx(a), int(w[lo + i]), hx(fs), a - fs))
    print("\n".join(out))


if __name__ == "__main__":
    main()
