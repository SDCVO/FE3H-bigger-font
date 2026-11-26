"""Emulation test for the line pitch fix in tools/set_dialogue_font.py.

    py -I test_pitch_fix.py [--all]

Runs the label-draw routine's code from main+0x5ee364 (the size load) through the size call main+0x389a10 and back to
main+0x5ee45c in an ARM64 emulator (unicorn), once on the original program and once with the PITCH_FIX words applied, for
every combination of language mode, the two text-object flags it tests and several font sizes, and checks that:
  * at size 40 (the original) everything is bit-identical to the original program (apart from the two scratch registers
    s4, s5 the fix uses; they are caller-saved and hold nothing of value there);
  * for CJK modes the result is bit-identical to the original for every size;
  * for Latin and sizes above 40 only the extra line spacing differs: it is min(12, 54 - cell) in both places
    (s1, the second float argument of the size call, and the label window's field +0x294), and the size call stores it as
    the text object's line spacing (text+0x58) exactly as the original stores 12.0 there; everything else is identical."""
import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I leaves the script's folder out of the path
import nso_tools  # noqa: E402
import set_dialogue_font as sdf  # noqa: E402

START, CALL, AFTER = 0x5EE364, 0x5EE458, 0x5EE45C  # the size load, the size call, the instruction after it
BASE, STACK, THIS, TEXT, CELL = 0x10000000, 0x20000000, 0x30000000, 0x31000000, 0x32000000
f32 = lambda v: struct.unpack("<f", struct.pack("<f", v))[0]
bits = lambda v: struct.unpack("<I", struct.pack("<f", v))[0]
S1, SPACING, ARRIVED, TEXT58 = 1, 23, 24, 6   # indexes into the lists run() returns
SCRATCH = (4, 5)  # s4, s5: the fix keeps its two constants there; the size call does not read them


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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--all", action="store_true", help="every language mode 0..15")
    ap.add_argument("--main", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "extract", "exefs_update", "main"))
    a = ap.parse_args()
    try:
        from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
    except ImportError:
        raise SystemExit("unicorn is not installed in the virtual environment (pip install unicorn)")
    flat, _ = nso_tools.flat(open(a.main, "rb").read())
    size = (len(flat) + 0xFFF) & ~0xFFF
    machines = []
    for patched in (False, True):
        uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        uc.mem_map(BASE, size)
        uc.mem_write(BASE, bytes(flat))
        for lo, hi in ((STACK, 0x10000), (THIS, 0x400), (TEXT, 0x20000), (CELL, 0x1000)):
            uc.mem_map(lo, hi)
        if patched:
            for addr, old, new in sdf.PITCH_FIX:
                assert struct.unpack_from("<I", flat, addr)[0] == old, "main+0x%x does not hold %08x" % (addr, old)
                uc.mem_write(BASE + addr, struct.pack("<I", new))
        machines.append(uc)
    orig, patched = machines
    modes = range(16) if a.all else (0, 1, 2, 5, 8, 9, 10, 11, 12, 13)
    cases = fails = 0
    for mode in modes:
        for flag_b in (0, 1):
            for flag_a in (0, 1):
                for n in (30, 36, 40, 41, 44, 46, 48, 50, 52, 56, 58):
                    cases += 1
                    o, oa = run(orig, n, mode, flag_a, flag_b)
                    p, pa = run(patched, n, mode, flag_a, flag_b)
                    latin = o[S1] == bits(12.0)
                    # the fix's arithmetic in float32: cell = float32(float32(n) * float32(1.05)), spacing = min(12, 54 - cell)
                    want = bits(min(f32(12.0), f32(54.0 - f32(n * f32(1.05))))) if latin and n > 40 else o[S1]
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
    print("%d cases, %d mismatches" % (cases, fails))
    raise SystemExit(1 if fails else 0)


if __name__ == "__main__":
    main()
