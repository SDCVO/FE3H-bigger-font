"""Emulation tests for the dialogue text further left: the shifted variant of the line pitch fix in tools/set_dialogue_font.py.

    py -I test_dialogue_shift.py [--all] [--ips FILE]

Runs the label-draw routine's code from main+0x5ee364 (the size load) through the size call main+0x389a10 and back to
main+0x5ee45c in an ARM64 emulator (unicorn), with the harness of tools/test_pitch_fix.py, on three programs: the original,
the line pitch fix (the mod as it is) and its shifted variant, plain and under the UI scale mod's factors. Every
combination of language mode, the two text-object flags, several font sizes and several shifts is run, and the test checks:
  * every run arrives at the size call and comes back;
  * for CJK modes the shifted variant is bit-identical to the fix (and without a factor to the original program), apart
    from the scratch registers s4, s5;
  * for Latin and font sizes up to 40 it is bit-identical to the fix (and without a factor to the original program),
    apart from s4, s5, s6, and its x is the original program's x to the last bit: the other labels of the family are not moved;
  * for Latin and sizes above 40 (the dialogue) only x differs from the original program, by exactly the shift; the line
    spacing, the cell, y and the text object's fields are those of the fix.

Then the words, in memory: what a patch file would hold is recognised and compared with what the project builds
(set_dialogue_font.fix_of and check_fix_words). Other correct builds pass: other shifts, other line pitches, the fix
without a shift, nothing of the dialogue. Wrong copies are each refused: every word missing on its own, every word but the
three constants changed on its own, a stray word inside the routine, the two variants mixed, the offset in another
instruction form, an offset that is not 2 + a multiple of 1/16 px, and shifts the tool must refuse. (Another value in one
of the constants is another correct build, not a wrong copy.)

With --ips FILE only the emulation runs, on the program as that patch file leaves it (a built mod): its shift, line pitch
and factor are read from the file and its words are compared with the project's, so that the shifted dialogue text of a
built mod is tested as it is shipped."""
import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I leaves the script's folder out of the path
import nso_tools  # noqa: E402
import set_dialogue_font as sdf  # noqa: E402
import set_ui_scale as sus  # noqa: E402
import test_pitch_fix as tpf  # noqa: E402

X, Y, S6 = 21, 22, 6  # in the lists tpf.run() returns: the position x and y (after 12 float registers, 7 integer ones and the size pair), and s6
X0 = 400.0            # where tpf.run() puts the text before the Latin part (s0 at main+0x5ee364)
SHIFTS = (20.0, 60.0, 60.5, 94.0)
CONSTANTS = (sdf.SHIFT_PITCH_WORD, sdf.SHIFT_LOW, sdf.SHIFT_HIGH)  # another value here is another correct build
bits, unbits, f32 = tpf.bits, tpf.unbits, tpf.f32


def words_of(fix):
    """what a patch file holds for a fix: {main+address: new word} of the words that differ from the program"""
    return dict((a_, n) for a_, o, n in fix if o != n)


def refused(words):
    """whether the project's reader sends these words away"""
    try:
        variant = sdf.fix_of(words)
        if variant is None:
            raise SystemExit("no dialogue part")
        sdf.check_fix_words(words, variant[2])
    except SystemExit:
        return True
    return False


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
        uc.mem_map(tpf.BASE, size)
        uc.mem_write(tpf.BASE, bytes(flat))
        for lo, hi in ((tpf.STACK, 0x10000), (tpf.THIS, 0x400), (tpf.TEXT, 0x20000), (tpf.CELL, 0x1000)):
            uc.mem_map(lo, hi)
        for addr, old, new in words:
            if old is not None:
                assert struct.unpack_from("<I", flat, addr)[0] == old, "main+0x%x does not hold %08x" % (addr, old)
            uc.mem_write(tpf.BASE + addr, struct.pack("<I", new))
        return uc

    orig = machine([])
    configs = []  # (factor, the machine with the fix, {shift: the machine with the shifted variant})
    if a.ips:
        ips = sus.ips_words(open(a.ips, "rb").read())
        variant = sdf.fix_of(ips)
        if variant is None:
            print("%s: no dialogue part (nothing changed in the label-draw routine): nothing to test" % os.path.basename(a.ips))
            raise SystemExit(0)
        shift, base, fix = variant
        sdf.check_fix_words(ips, fix, a.ips)
        w = ips.get(sus.CODE_FACTOR_WORD)
        scale = sus.imm8_value((w >> 13) & 0xFF) if w is not None and (w & tpf.FMOV_MASK) == tpf.FMOV_WORD else 1.0
        origs = dict((a_, o) for a_, o, n in fix)
        origs.update(dict(sus.CODE_ORIGINAL))
        origs.update(dict(sus.LAYOUT_ORIGINAL))
        pct = (scale - 1.0) * 100.0  # the factor as the percentage tools/set_ui_scale.py names its steps by (x1.125 = 12.5)
        configs.append((scale, machine(list(sdf.pitch_fix(base)) + list(sus.scale_words(pct, layout=False) if pct else [])),
                        {shift: machine([(a_, origs.get(a_), n) for a_, n in sorted(ips.items())])}))
        print("%s: dialogue text %g px further left, line pitch %g px before the factor x%g (%d words)" % (os.path.basename(a.ips), shift, base, scale, len(ips)))
    else:
        for scale, pct in ((1.0, 0),) + tpf.SCALES:
            base = sdf.PITCH / scale
            extra = list(sus.scale_words(pct, layout=False) if pct else [])
            configs.append((scale, machine(list(sdf.pitch_fix(base)) + extra), dict((shift, machine(list(sdf.shifted_fix(base, shift)) + extra)) for shift in SHIFTS)))

    modes = range(16) if a.all else (0, 1, 2, 5, 8, 9, 10, 11, 12, 13)
    cases = fails = 0

    def same(p, q, skip):
        return all(x == y for k, (x, y) in enumerate(zip(p, q)) if k not in skip)

    for mode in modes:
        for flag_b in (0, 1):
            for flag_a in (0, 1):
                for n in tpf.SIZES:
                    o, oa = tpf.run(orig, n, mode, flag_a, flag_b)
                    latin = o[tpf.S1] == bits(12.0)
                    for scale, classic, shifted in configs:
                        c, ca = tpf.run(classic, n, mode, flag_a, flag_b)
                        plain = scale == 1.0
                        for shift, uc in sorted(shifted.items()):
                            cases += 1
                            q, qa = tpf.run(uc, n, mode, flag_a, flag_b)
                            ok = o[tpf.ARRIVED] and o[-1] and q[tpf.ARRIVED] and q[-1]
                            why = "did not arrive"
                            if ok and not latin:
                                ok, why = same(q, c, (4, 5)) and qa == ca and (not plain or (same(q, o, (4, 5)) and qa == oa)), \
                                    "a CJK mode differs from the fix (or, without a factor, from the original program)"
                            if ok and latin and n <= sdf.ORIGINAL:
                                ok, why = same(q, c, (S6,)) and qa == ca and q[X] == o[X] \
                                    and (not plain or (same(q, o, (4, 5, S6)) and qa == oa)), "a label that is not the dialogue was moved or changed"
                            if ok and latin and n > sdf.ORIGINAL:
                                # x is the text's x (X0) less what the variant subtracts, 2 + shift, in single precision
                                ok = (same(q, c, (S6, X)) and qa == ca and q[X] == bits(X0 - f32(2.0 + shift))
                                      and unbits(o[X]) - unbits(q[X]) == shift and q[Y] == o[Y])
                                why = "the dialogue's x is not exactly %g px further left, or something else differs" % shift
                            if not ok:
                                fails += 1
                                if fails <= 8:
                                    print("MISMATCH mode %d flagA %d flagB %d size %d factor x%g shift %g: latin %s, x %.3f (original %.3f, fix %.3f), y %.3f (original %.3f), "
                                          "s1 %08x (fix %08x), registers %s the fix, text fields %s the fix, arrived %s: %s" % (
                                              mode, flag_a, flag_b, n, scale, shift, latin, unbits(q[X]), unbits(o[X]), unbits(c[X]), unbits(q[Y]), unbits(o[Y]),
                                              q[tpf.S1], c[tpf.S1], "same as" if same(q, c, (S6, X)) else "DIFFERENT from",
                                              "same as" if qa == ca else "DIFFERENT from", (o[tpf.ARRIVED], o[-1], q[tpf.ARRIVED], q[-1]), why))

    note = ""
    if not a.ips:
        good = bad = 0
        for base in (sdf.PITCH, sdf.PITCH / 1.125, sdf.PITCH / 1.0625):
            held = tpf.pitch_base(sdf.pitch_fix(base))  # the instruction holds the high half of the float: the nearest one with a zero low half
            for shift in SHIFTS + (0.5, 255.5, 12.0625):
                w = words_of(sdf.shifted_fix(base, shift))
                got = sdf.fix_of(w)
                sdf.check_fix_words(w, got[2])
                bad += got[0] != shift or got[1] != held or sorted(got[2]) != sorted(sdf.shifted_fix(base, shift))
                good += 1
            w = words_of(sdf.pitch_fix(base))
            got = sdf.fix_of(w)
            sdf.check_fix_words(w, got[2])
            bad += got[0] != 0.0 or got[1] != held
            good += 1
        bad += sdf.fix_of({sdf.SIZE_WORDS[0][0]: sdf.size_word(8, 46)}) is not None  # sizes only: nothing of the routine
        good += 1
        copies = taken = 0
        whole = words_of(sdf.shifted_fix(sdf.PITCH / 1.125, 60.0))

        def wrong_copy(w, what):
            nonlocal copies, taken
            copies += 1
            if not refused(w):
                taken += 1
                print("ACCEPTED, wrongly: %s" % what)

        for a_ in sorted(whole):
            w = dict(whole)
            del w[a_]
            wrong_copy(w, "main+%x missing" % a_)
            if a_ not in CONSTANTS:
                w = dict(whole)
                w[a_] ^= 0x20
                wrong_copy(w, "main+%x changed" % a_)
        w = dict(whole)
        w[0x5EE398] = 0xD503201F                                        # a stray word inside the routine
        wrong_copy(w, "a stray word at main+5ee398")
        w = dict(whole)
        w[sdf.PITCH_WORD] = whole[sdf.SHIFT_PITCH_WORD]                 # the variant's constant in the fix's place: the two mixed
        wrong_copy(w, "the two variants mixed")
        w = dict(whole)
        w[sdf.SHIFT_LOW], w[sdf.SHIFT_HIGH] = sdf._movk(12, (w[sdf.SHIFT_LOW] >> 5) & 0xFFFF, 16), sdf._movz(12, (w[sdf.SHIFT_HIGH] >> 5) & 0xFFFF)
        wrong_copy(w, "the offset in another instruction form")         # movk where movz belongs and the other way round
        w = dict(whole)
        w[sdf.SHIFT_LOW] = sdf._movz(12, 0x7FC0)
        wrong_copy(w, "an offset that is not 2 + a multiple of 1/16 px")
        bad_shifts = 0
        for shift in (0, -5, 300, 60.3, 0.001, float("nan")):
            try:
                sdf.check_shift(shift)
            except SystemExit:
                bad_shifts += 1
        note = "; words: %d correct builds, %d wrong; %d wrong copies, %d accepted; %d of %d bad shifts refused" % (
            good, bad, copies, taken, bad_shifts, 6)
        fails += bad + taken + (6 - bad_shifts)
    print("%d cases (each on the original, the fix and the shifted variant), %d mismatches%s" % (cases, fails, note))
    raise SystemExit(1 if fails else 0)


if __name__ == "__main__":
    main()
