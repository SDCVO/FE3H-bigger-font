"""Emulation tests for the line pitch fix in tools/set_dialogue_font.py.

    py -I test_pitch_fix.py [--all] [--ips FILE]

Runs the label-draw routine's code from main+0x5ee364 (the size load) through the size call main+0x389a10 and back to
main+0x5ee45c in an ARM64 emulator (unicorn), once on the original program and once with the pitch-fix words applied, for
every combination of language mode, the two text-object flags it tests and several font sizes, and checks that:
  * at size 40 (the original) everything is bit-identical to the original program (apart from the two scratch registers
    s4, s5 the fix uses; they are caller-saved and hold nothing of value there);
  * for CJK modes the result is bit-identical to the original for every size;
  * for Latin and sizes above 40 only the extra line spacing differs: it is min(12, base - cell) in both places
    (s1, the second float argument of the size call, and the label window's field +0x294), and the size call stores it as
    the text object's line spacing (text+0x58) exactly as the original stores 12.0 there; everything else is identical.
    base is the line pitch the fix keeps, read from the fix's own constant word (54 px).

Then the same with the UI scale mod's part for program-sized text (tools/set_ui_scale.py; the factors x1.0625, x1.125 and
x1.1875, the steps 6.25, 12.5 and 18.75 %) applied as well and the fix built for it (its constant 54 / factor): the generic
size routine then scales cell and spacing alike, and the test checks that s1 and +0x294 are still min(12, base - cell)
before that, that the stored cell and line spacing (text+0x40, +0x44, +0x58) are the factor times those, and that for Latin
sizes above 40 the resulting line pitch (cell + spacing) is 54 px within 0.2 px (the constant is a float with a zero low half).

With --ips only the second half runs, on the program as the given IPS patch file leaves it: the label size is read from the
file's size instruction, the factor from its scale words (1.0 without them) and the pitch base from its constant word, so that
the dialogue part of a built mod (also of the combined mod of tools/set_bigger_text.py) is tested as it is shipped."""
import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I leaves the script's folder out of the path
import nso_tools  # noqa: E402
import set_dialogue_font as sdf  # noqa: E402
import set_ui_scale as sus  # noqa: E402

START, CALL, AFTER = 0x5EE364, 0x5EE458, 0x5EE45C  # the size load, the size call, the instruction after it
BASE, STACK, THIS, TEXT, CELL = 0x10000000, 0x20000000, 0x30000000, 0x31000000, 0x32000000
f32 = lambda v: struct.unpack("<f", struct.pack("<f", v))[0]
bits = lambda v: struct.unpack("<I", struct.pack("<f", v))[0]
unbits = lambda b: struct.unpack("<f", struct.pack("<I", b))[0]
S1, SPACING, ARRIVED, TEXT58 = 1, 23, 24, 6  # indexes into the lists run() returns
CELL_W, CELL_H = 0, 1  # indexes of text+0x40 and +0x44 in the list after the size call
SCRATCH = (4, 5)  # s4, s5: the fix keeps its two constants there; the size call does not read them
SCALES = ((1.0625, 6.25), (1.125, 12.5), (1.1875, 18.75))  # (factor, step) of the UI scale mod the second half of the test works with
SIZES = (30, 36, 40, 41, 44, 46, 48, 50, 52, 56, 58)
FMOV_MASK, FMOV_WORD = 0xFFE01FE0, 0x1E201000  # fmov (scalar, immediate), single precision, destination register 0


def run(uc, size, mode, flag_a, flag_b):
    """set up memory and registers as they are at main+0x5ee364, emulate to the size call and through it"""
    from unicorn import arm64_const as R
    uc.mem_write(STACK, bytes(0x10000))
    uc.mem_write(THIS, bytes(0x400))
    uc.mem_write(TEXT, bytes(0x20000))
    uc.mem_write(CELL, struct.pack("<Q", TEXT))
    uc.mem_write(BASE + 0x1AA8758, struct.pack("<Q", CELL))  # x21 = &text pointer, x0 = text
    uc.mem_write(THIS + 0x290, struct.pack("<i", size))
    uc.mem_write(TEXT + 0x158, struct.pack("<i", mode))
    uc.mem_write(TEXT + 0xAE, bytes([flag_a]))
    uc.mem_write(TEXT + 0x16A04, bytes([flag_b]))
    for r in range(29):
        uc.reg_write(getattr(R, "UC_ARM64_REG_X%d" % r), 0)
    for r in range(32):
        uc.reg_write(getattr(R, "UC_ARM64_REG_S%d" % r), 0)
    x29 = STACK + 0x2000
    uc.reg_write(R.UC_ARM64_REG_X19, THIS)
    uc.reg_write(R.UC_ARM64_REG_X29, x29)
    uc.reg_write(R.UC_ARM64_REG_X22, x29 - 0x60)
    uc.reg_write(R.UC_ARM64_REG_SP, STACK + 0x8000)
    uc.reg_write(R.UC_ARM64_REG_S0, bits(400.0))   # position x
    uc.reg_write(R.UC_ARM64_REG_S3, bits(840.0))   # position y
    uc.emu_start(BASE + START, BASE + CALL)
    at_call = [uc.reg_read(getattr(R, "UC_ARM64_REG_S%d" % r)) for r in range(12)]
    at_call += [uc.reg_read(getattr(R, "UC_ARM64_REG_X%d" % r)) for r in (0, 1, 2, 3, 4, 5, 6)]
    x22 = uc.reg_read(R.UC_ARM64_REG_X22)
    at_call += list(struct.unpack("<4I", uc.mem_read(x22, 16)))          # size pair and position
    at_call.append(struct.unpack("<I", uc.mem_read(THIS + 0x294, 4))[0])  # the label window's extra spacing
    at_call.append(uc.reg_read(R.UC_ARM64_REG_PC) == BASE + CALL)
    uc.emu_start(BASE + CALL, BASE + AFTER)   # the size call (main+0x389a10) and its return
    after = list(struct.unpack("<8I", uc.mem_read(TEXT + 0x40, 32)))       # text+0x40 .. text+0x5c
    after.append(uc.reg_read(R.UC_ARM64_REG_PC) == BASE + AFTER)
    return at_call, after


def pitch_base(fix):
    """the line pitch a pitch fix keeps: the float its constant word loads at main+0x5ee3d0"""
    word = next(new for addr, old, new in fix if addr == sdf.PITCH_WORD)
    return unbits(((word >> 5) & 0xFFFF) << 16)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--all", action="store_true", help="every language mode 0..15")
    ap.add_argument("--main", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "extract", "exefs_update", "main"))
    ap.add_argument("--ips", help="test the program as this IPS patch file leaves it (a built mod) instead of the built lists")
    a = ap.parse_args()
    try:
        from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
    except ImportError:
        raise SystemExit("unicorn is not installed in the virtual environment (pip install unicorn)")
    flat, _ = nso_tools.flat(open(a.main, "rb").read())
    size = (len(flat) + 0xFFF) & ~0xFFF

    def machine(words):
        """a machine with [(main+address, original word or None, new word)] applied"""
        uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        uc.mem_map(BASE, size)
        uc.mem_write(BASE, bytes(flat))
        for lo, hi in ((STACK, 0x10000), (THIS, 0x400), (TEXT, 0x20000), (CELL, 0x1000)):
            uc.mem_map(lo, hi)
        for addr, old, new in words:
            if old is not None:
                assert struct.unpack_from("<I", flat, addr)[0] == old, "main+0x%x does not hold %08x" % (addr, old)
            uc.mem_write(BASE + addr, struct.pack("<I", new))
        return uc

    modes = range(16) if a.all else (0, 1, 2, 5, 8, 9, 10, 11, 12, 13)
    orig = machine([])
    if a.ips:
        # the program as the file leaves it: the dialogue's size from its size instruction, the factor from its scale words,
        # the pitch base from its constant word (the pitch fix can only be all there or not at all)
        ips = sus.ips_words(open(a.ips, "rb").read())
        # the label size of both constructors that take it (`movz w<reg>, #N`), which must be the same
        def size_at(a_, r):
            w = ips.get(a_)
            return (w >> 5) & 0xFFFF if w is not None and (w & 0xFFE0001F) == 0x52800000 | r else None
        sizes_ = [size_at(a_, r) for a_, r, _ in sdf.SIZE_WORDS]
        if sizes_ == [None, None] and not any(a_ in ips for a_, _, _ in sdf.PITCH_FIX):
            print("%s: no dialogue part (neither size instruction, no line pitch fix): nothing to test" % os.path.basename(a.ips))
            raise SystemExit(0)
        if sizes_[0] is None or sizes_[1] != sizes_[0]:
            raise SystemExit("main+%x and main+%x of %s must both hold the same dialogue label size (movz w, #N), not %s" % (
                sdf.SIZE_WORDS[0][0], sdf.SIZE_WORDS[1][0], a.ips, sizes_))
        label = sizes_[0]
        w = ips.get(sus.CODE_FACTOR_WORD)
        scale = sus.imm8_value((w >> 13) & 0xFF) if w is not None and (w & FMOV_MASK) == FMOV_WORD else 1.0
        word = ips.get(sdf.PITCH_WORD)
        if word is None:  # no pitch fix in the file
            base = sdf.PITCH
            if any(a_ in ips for a_, _, _ in sdf.PITCH_FIX):
                raise SystemExit("%s holds only part of the pitch fix" % a.ips)
        else:
            if (word & 0xFFE0001F) != 0x52A0000A:  # movz w10, #imm16, lsl #16
                raise SystemExit("main+%x of %s holds %08x, not the pitch constant instruction" % (sdf.PITCH_WORD, a.ips, word))
            base = unbits(((word >> 5) & 0xFFFF) << 16)
            expected = sdf.pitch_fix(base)  # the fix as this project builds it for that base, or the file is not understood
            wrong = ["main+%x holds %08x, expected %08x" % (a_, ips.get(a_, 0), n) for a_, o, n in expected if ips.get(a_) != n]
            extra = [a_ for a_ in ips if a_ in dict((a_, o) for a_, o, n in sdf.PITCH_FIX) and a_ not in dict((a_, n) for a_, o, n in expected)]
            if wrong or extra:
                raise SystemExit("%s does not hold the pitch fix as this project builds it:\n  %s" % (a.ips, "\n  ".join(wrong)))
        origs = dict((a_, o) for a_, o, n in sdf.PITCH_FIX)
        origs.update(dict(sus.CODE_ORIGINAL))
        origs.update(dict(sus.LAYOUT_ORIGINAL))
        scaled = [(scale, machine([(a_, origs.get(a_), n) for a_, n in sorted(ips.items())]), base)]
        sizes, plain = (label,), False
        print("%s: label size %d, factor x%g, pitch base %g px (%d words)" % (os.path.basename(a.ips), label, scale, base, len(ips)))
    else:
        plain, sizes = True, SIZES
        scaled = []  # (factor, machine, the pitch base of its fix) for each UI scale factor
        for scale, pct in SCALES:
            fix = sdf.pitch_fix(sdf.PITCH / scale)
            base_scaled = pitch_base(fix)
            # the constant is a float with a zero low half, so the pitch it keeps is 54 px only within about 0.1 px
            assert abs(base_scaled * scale - sdf.PITCH) < 0.2, "the fix for x%g keeps %.3f px, not %.1f" % (scale, base_scaled * scale, sdf.PITCH)
            scaled.append((scale, machine(list(fix) + sus.scale_words(pct, layout=False)), base_scaled))
        patched = machine(sdf.PITCH_FIX)
    cases = fails = 0
    for mode in modes:
        for flag_b in (0, 1):
            for flag_a in (0, 1):
                for n in sizes:
                    cases += 1
                    o, oa = run(orig, n, mode, flag_a, flag_b)
                    latin = o[S1] == bits(12.0)
                    if plain:
                        p, pa = run(patched, n, mode, flag_a, flag_b)
                        # the fix's arithmetic in float32: cell = float32(float32(n) * float32(1.05)), spacing = min(12, 54 - cell)
                        want = bits(min(f32(12.0), f32(sdf.PITCH - f32(n * f32(1.05))))) if latin and n > 40 else o[S1]
                        same_rest = all(x == y for k, (x, y) in enumerate(zip(o, p)) if k not in (S1, SPACING) + SCRATCH)
                        same_text = all(x == y for k, (x, y) in enumerate(zip(oa[:-1], pa[:-1])) if k != TEXT58)
                        ok = (o[ARRIVED] and o[-1] and p[ARRIVED] and p[-1]
                              and p[S1] == want and p[SPACING] == want          # s1 at the call and +0x294
                              and pa[TEXT58] == want                            # stored by the size call as text+0x58
                              and oa[TEXT58] == o[S1]                           # the original stores its 12.0 / 20.0 there
                              and same_rest and same_text)                      # everything else bit-identical
                        if not ok:
                            fails += 1
                            if fails <= 8:
                                print("MISMATCH mode %d flagA %d flagB %d size %d: latin %s, s1 %08x (want %08x, orig %08x), +0x294 %08x, "
                                      "text+0x58 %08x (orig %08x), rest %s, text fields %s, arrived %s" % (
                                          mode, flag_a, flag_b, n, latin, p[S1], want, o[S1], p[SPACING], pa[TEXT58], oa[TEXT58],
                                          "same" if same_rest else "DIFFERENT", "same" if same_text else "DIFFERENT",
                                          (o[ARRIVED], o[-1], p[ARRIVED], p[-1])))
                    # under each UI scale factor: the fix aims at 54 / factor before the generic size routine scales cell and spacing
                    # (for Latin sizes that keeps the pitch at 54 px whenever the cell alone would pass 54 - 12 px before the factor)
                    for scale, uc_scaled, base_scaled in scaled:
                        s, sa = run(uc_scaled, n, mode, flag_a, flag_b)
                        want_s = bits(min(f32(12.0), f32(f32(base_scaled) - f32(n * f32(1.05))))) if latin else o[S1]
                        pitch = f32(unbits(sa[CELL_W]) + unbits(sa[TEXT58]))
                        ok_s = (s[ARRIVED] and s[-1] and s[S1] == want_s and s[SPACING] == want_s
                                and sa[CELL_W] == bits(f32(scale) * unbits(oa[CELL_W])) and sa[CELL_H] == bits(f32(scale) * unbits(oa[CELL_H]))
                                and sa[TEXT58] == bits(f32(scale) * unbits(want_s))
                                and (not latin or (abs(pitch - sdf.PITCH) < 0.2 if n > 40 else pitch <= sdf.PITCH + 0.2)))
                        if not ok_s:
                            fails += 1
                            if fails <= 8:
                                print("MISMATCH (with the UI scale x%g) mode %d flagA %d flagB %d size %d: latin %s, s1 %08x (want %08x), +0x294 %08x, "
                                      "cell %08x (orig %08x), text+0x58 %08x (want %08x), pitch %.2f px, arrived %s" % (
                                          scale, mode, flag_a, flag_b, n, latin, s[S1], want_s, s[SPACING], sa[CELL_W], oa[CELL_W],
                                          sa[TEXT58], bits(f32(scale) * unbits(want_s)), pitch, (s[ARRIVED], s[-1])))
    print("%d cases (each with %d program%s), %d mismatches" % (cases, len(scaled), " as patched" if a.ips else " UI scale factors", fails))
    raise SystemExit(1 if fails else 0)


if __name__ == "__main__":
    main()
