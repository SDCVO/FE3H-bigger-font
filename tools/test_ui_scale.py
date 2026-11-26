"""Emulation test for the UI text scale of tools/set_ui_scale.py and of a built patch file.

    py -I test_ui_scale.py [--all] [--main FILE] [--ips FILE]

Without --ips, in an ARM64 emulator (unicorn), on the original program and with the scale words applied for several factors
(and once with different factors for the two text kinds):
  1. The font copy of the text pane initialisation (main+0x7f6904 .. main+0x7f6958), for pane font sizes and with the
     "scaled" flag (bit 4 of pane+0x5f) clear and set:
       - flag clear: the original stores the pane's font sizes as they are (+0xf8 from pane+0x70, +0xfc from pane+0x74); the
         patch stores float32(font x * factor) in both fields; apart from that, and the registers it works on (w8, s8, s9),
         registers and memory are bit-identical and both programs arrive at main+0x7f6958;
       - flag set: both take the same branch to the game's own scaled path (stopped at main+0x7f6920) with identical state.
  2. Begin text (main+0x3897a0 .. main+0x389900, up to its first call) run on the window each program left, for every
     combination of language mode and the two text flags it tests: the text object's words differ exactly in the fields made
     from the cell (+0x40, +0x44, +0x48, +0x4c, +0x50 and, on the ruby path, +0x88), and in both programs those equal what
     the same operations give for the respective cell (computed in float32 here).
  3. The generic text size routine (main+0x389a10, run to its return), which all program-sized text goes through, for size
     pairs, language modes, the two text flags and with and without resolution scaling: the text object's words differ
     exactly in the fields the routine's scale factor goes into (+0x40, +0x44, +0x48, +0x54, +0x58 and, on the ruby path,
     +0x4c, +0x50, +0x88), and in both programs those equal the float32 computation with the respective factor (1.0, or the
     patch's); with resolution scaling in the 720p mode both programs are bit-identical (the factor stays 2/3 there).
  4. The frame size getters of one pop-up family (main+0x661d50, main+0x6635b0) when the optional frame words are applied:
     the frame grows by the factor, the 52 px per line stay.
With --ips the same parts 1 to 4 run on the program as the given IPS patch file leaves it, so that a built mod is tested as
it is shipped: the factors are read from the file's own words, each part must be in the file completely or not at all and
with the words this project builds, and a part that is not in the file is skipped.
The vertical font size of every text pane seen in the game's layouts equals the horizontal one, which is what lets the patch
store one value in both fields."""
import argparse
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I leaves the script's folder out of the path
import nso_tools  # noqa: E402
import set_ui_scale as sus  # noqa: E402

COPY, AFTER_COPY, SCALED_PATH = 0x7F6904, 0x7F6958, 0x7F6920  # the font copy, the instruction after it, the scaled path
BEGIN, BEGIN_STOP = 0x3897A0, 0x389900  # begin text, its first call
GENERIC, GENERIC_RET = 0x389A10, 0x389BF8  # the generic text size routine, its return
WIDTH_GETTER, WIDTH_RET = 0x661D50, 0x661DC4    # the message pop-up family's frame width (767 + 52 px per extra line) and its return
HEIGHT_GETTER, HEIGHT_RET = 0x6635B0, 0x6635E8  # its frame height (267 + 52 px per line) and its return
FRAME_BASE = {WIDTH_GETTER: 767.0, HEIGHT_GETTER: 267.0}
FRAME_SPECIAL = 937.0  # what the width getter returns for exactly three lines
OBJ, VT, STUB = 0x36000000, 0x37000000, 0x38000000  # a pop-up object, its vtable, two stub methods that return a line count
MODE_GLOBAL = 0x1A361E8  # the screen mode the routine asks for when a caller wants resolution scaling (1 = the 720p mode)
LOW_RES_FACTOR = 0xCB7690  # the factor it then multiplies with in that mode
BASE, STACK, WINDOW, SECTION, TEXT, CELL = 0x10000000, 0x20000000, 0x30000000, 0x31000000, 0x32000000, 0x33000000
FONT, SIZE = 0x34000000, 0x35000000  # the font source record and the size pair handed to the generic size routine
PATTERN = bytes(range(256)) * 4  # fills the window so that an unexpected write would show
FONTS = (26, 28, 30, 36, 40, 44, 52, 60, 100)
STEPS = (1, 3, 4, 5, 8)  # n: factor 1 + n/16
SKIP_REGS = (8, 31 + 8, 31 + 9)  # of the register list: w8, s8, s9 (the registers the copy works in)
CELL_FIELDS = (0x40, 0x44, 0x48, 0x4C, 0x50)  # text object fields made from the cell
GLO, GHI = 0x38, 0xC8  # the text object words compared after the generic size routine
GENERIC_ALWAYS = (0x40, 0x44, 0x48, 0x54, 0x58)  # fields its scale factor always goes into
GENERIC_RUBY = (0x4C, 0x50, 0x88)  # and these on the ruby path only
LO, HI = 0x38, 0x1B0  # the text object words compared
SPACING = (1.5, 12.0)  # the two float arguments (v0, v1) the routine stores as text+0x54 and +0x58 (non-zero, so that both differ under the patch)
f32 = np.float32
bits = lambda v: struct.unpack("<I", struct.pack("<f", float(v)))[0]
unbits = lambda b: struct.unpack("<f", struct.pack("<I", b))[0]


def regs_read(uc, R):
    return ([uc.reg_read(getattr(R, "UC_ARM64_REG_X%d" % r)) for r in range(31)]
            + [uc.reg_read(getattr(R, "UC_ARM64_REG_S%d" % r)) for r in range(32)])


def regs_zero(uc, R):
    for r in range(31):
        uc.reg_write(getattr(R, "UC_ARM64_REG_X%d" % r), 0)
    for r in range(32):
        uc.reg_write(getattr(R, "UC_ARM64_REG_S%d" % r), 0)


def copy_font(uc, font, flags):
    """run the font copy for a pane with this font size (x = y) and this byte at pane+0x5f
    -> (registers, window bytes, pane bytes, arrived)"""
    from unicorn import arm64_const as R
    uc.mem_write(WINDOW, PATTERN)
    uc.mem_write(SECTION, bytes(0x200))
    uc.mem_write(SECTION + 0x70, struct.pack("<ff", font, font))
    uc.mem_write(SECTION + 0x5F, bytes([flags]))
    regs_zero(uc, R)
    uc.reg_write(R.UC_ARM64_REG_X23, WINDOW)
    uc.reg_write(R.UC_ARM64_REG_X27, SECTION)
    uc.reg_write(R.UC_ARM64_REG_X21, WINDOW + 0xF0)
    stop = SCALED_PATH if flags & 0x10 else AFTER_COPY
    uc.emu_start(BASE + COPY, BASE + stop)
    pane = bytearray(0x200)
    pane[0x5F] = flags
    pane[0x70:0x78] = struct.pack("<ff", font, font)
    return regs_read(uc, R), bytes(uc.mem_read(WINDOW, 0x400)), bytes(uc.mem_read(SECTION, 0x200)) == bytes(pane), \
        uc.reg_read(R.UC_ARM64_REG_PC) == BASE + stop


def begin_text(uc, mode, flag_a, flag_b):
    """run begin text on the window as it is -> (the text object's words from +0x38 on, arrived at the first call)"""
    from unicorn import arm64_const as R
    uc.mem_write(STACK, bytes(0x10000))
    uc.mem_write(TEXT, bytes(0x20000))
    uc.mem_write(CELL, struct.pack("<Q", TEXT))
    uc.mem_write(BASE + 0x1AA8758, struct.pack("<Q", CELL))  # x26 = [[main+0x1aa8758]] = the text object
    uc.mem_write(TEXT + 0x158, struct.pack("<i", mode))
    uc.mem_write(TEXT + 0xAE, bytes([flag_a]))
    uc.mem_write(TEXT + 0x16A04, bytes([flag_b]))
    regs_zero(uc, R)
    uc.reg_write(R.UC_ARM64_REG_SP, STACK + 0x8000)
    uc.reg_write(R.UC_ARM64_REG_X29, STACK + 0x4000)
    uc.reg_write(R.UC_ARM64_REG_X0, WINDOW)
    uc.reg_write(R.UC_ARM64_REG_X20, WINDOW)
    for r, v in ((2, 0x2E), (3, 1), (4, 1), (5, 1), (6, 0xFF)):
        uc.reg_write(getattr(R, "UC_ARM64_REG_X%d" % r), v)
    uc.emu_start(BASE + BEGIN, BASE + BEGIN_STOP)
    words = list(struct.unpack("<%dI" % ((HI - LO) // 4), uc.mem_read(TEXT + LO, HI - LO)))
    return words, uc.reg_read(R.UC_ARM64_REG_PC) == BASE + BEGIN_STOP


def expected(font, k, ruby):
    """the text object's cell-derived fields (offset -> word) for a font size and a factor, in float32 as the code computes them"""
    f = f32(font) * f32(k) if k != 1 else f32(font)
    cell = f + f
    e = {0x40: cell, 0x44: cell, 0x50: cell / f32(52.0)}
    if ruby:
        e[0x48] = cell * f32(0.5)
        e[0x88] = (cell * f32(0.5)) * f32(0.5)
    else:
        e[0x48] = cell * f32(48.0) / f32(52.0)
        e[0x88] = f32(11.0)
    e[0x4C] = cell
    return {off: bits(v) for off, v in e.items()}


def ruby_path(mode, flag_a, flag_b):
    """begin text's decision as coded at main+0x3897e8..main+0x389834"""
    if flag_b and not flag_a:
        return False
    return mode in (0, 9, 10, 11)


def generic_ruby_path(mode, flag_a, flag_b):
    """the generic size routine's decision as coded at main+0x389a8c..main+0x389b24 (mask 0xa01, and mode 10 on the second
    normal path; a set second flag with a clear first one always takes the normal path)"""
    if flag_b and not flag_a:
        return False
    return mode in (0, 9, 10, 11)


def generic_size(uc, w, h, mode, flag_a, flag_b, res):
    """run the generic text size routine for the size pair {w, h}
    -> (the text object's words from +0x38 to +0xc8, the byte at text+0x16c8e, arrived at the return)"""
    from unicorn import arm64_const as R
    uc.mem_write(STACK, bytes(0x10000))
    uc.mem_write(TEXT, bytes(0x20000))
    uc.mem_write(FONT, bytes(0x1000))
    uc.mem_write(FONT, struct.pack("<Q", 0x0123456789ABCDEF))
    uc.mem_write(SIZE, struct.pack("<ff", w, h))
    uc.mem_write(CELL, struct.pack("<Q", TEXT))
    uc.mem_write(BASE + 0x1AA8758, struct.pack("<Q", CELL))  # the routine reads its flags from [[main+0x1aa8758]] (main+0x389a90)
    uc.mem_write(TEXT + 0x158, struct.pack("<i", mode))
    uc.mem_write(TEXT + 0xAE, bytes([flag_a]))
    uc.mem_write(TEXT + 0x16A04, bytes([flag_b]))
    regs_zero(uc, R)
    uc.reg_write(R.UC_ARM64_REG_SP, STACK + 0x8000)
    uc.reg_write(R.UC_ARM64_REG_X29, STACK + 0x4000)
    for r, v in ((0, TEXT), (1, FONT), (2, SIZE), (3, 0x22), (4, res), (5, 0x15), (6, 1)):
        uc.reg_write(getattr(R, "UC_ARM64_REG_X%d" % r), v)
    uc.reg_write(R.UC_ARM64_REG_S0, bits(SPACING[0]))
    uc.reg_write(R.UC_ARM64_REG_S1, bits(SPACING[1]))
    uc.emu_start(BASE + GENERIC, BASE + GENERIC_RET)
    words = list(struct.unpack("<%dI" % ((GHI - GLO) // 4), uc.mem_read(TEXT + GLO, GHI - GLO)))
    return words, bytes(uc.mem_read(TEXT + 0x16C8E, 1))[0], uc.reg_read(R.UC_ARM64_REG_PC) == BASE + GENERIC_RET


def expected_generic(w, h, k, ruby):
    """the text object's fields the routine's scale factor goes into (offset -> word), in float32 as the code computes them"""
    K = f32(k)
    e = {0x40: K * f32(w), 0x44: K * f32(h), 0x54: K * f32(SPACING[0]), 0x58: K * f32(SPACING[1])}
    if ruby:
        half = f32(w) * f32(0.5)
        e[0x48] = K * half
        e[0x4C] = K * f32(h)
        e[0x88] = K * (half * f32(0.5))
        e[0x50] = (K * f32(w)) / f32(52.0)
    else:
        e[0x48] = (K * (f32(w) * f32(48.0))) / f32(52.0)
    return {off: bits(v) for off, v in e.items()}


def frame_getter(uc, entry, ret, n, count, machine=0):
    """run one of the pop-up family's frame size getters on an object whose line count methods return `count`
    -> (s0, s1, arrived at the return). Each machine gets its own copy of the stub per count: the emulator keeps translated
    code, so overwriting a stub that has run once would not change what it does."""
    from unicorn import arm64_const as R
    body = struct.pack("<II", 0x52800000 | (count << 5), 0xD65F03C0)  # mov w0, #count ; ret
    stub = STUB + 0x40 * ((count + 1) + 8 * machine)
    uc.mem_write(stub, body + body)
    uc.mem_write(VT, bytes(0x1000))
    uc.mem_write(VT + 0x108, struct.pack("<Q", stub))
    uc.mem_write(VT + 0x120, struct.pack("<Q", stub + 8))
    uc.mem_write(OBJ, struct.pack("<Q", VT))
    regs_zero(uc, R)
    uc.reg_write(R.UC_ARM64_REG_SP, STACK + 0x8000)
    uc.reg_write(R.UC_ARM64_REG_X0, OBJ)
    uc.reg_write(R.UC_ARM64_REG_X2, n & 0xFFFFFFFF)
    uc.emu_start(BASE + entry, BASE + ret)
    return (uc.reg_read(R.UC_ARM64_REG_S0), uc.reg_read(R.UC_ARM64_REG_S1),
            uc.reg_read(R.UC_ARM64_REG_PC) == BASE + ret)


def frame_lines(entry, n, count):
    """the number of extra lines a frame size getter adds 52 px for: the width getter for n itself while it is below the
    count (never for exactly three lines, which has a width of its own); the height getter for the count"""
    if entry == HEIGHT_GETTER:
        return count
    return n if 0 <= n < count and n != 3 else 0


def factor_of(word):
    """the factor an `fmov s, #imm` word loads, or None when it is not one"""
    if word is not None and (word & 0xFFE01FE0) == 0x1E201000:
        return sus.imm8_value((word >> 13) & 0xFF)
    return None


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
        for lo, hi in ((STACK, 0x10000), (WINDOW, 0x1000), (SECTION, 0x1000), (TEXT, 0x20000), (CELL, 0x1000), (FONT, 0x1000), (SIZE, 0x1000),
                       (OBJ, 0x1000), (VT, 0x1000), (STUB, 0x1000)):  # whole pages
            uc.mem_map(lo, hi)
        for addr, old, new in words:
            if old is not None:
                assert struct.unpack_from("<I", flat, addr)[0] == old, "main+0x%x does not hold %08x" % (addr, old)
            uc.mem_write(BASE + addr, struct.pack("<I", new))
        return uc

    orig = machine([])
    # (factor of layout text or None when unpatched, factor of program-sized text or None, factor of the frame words or None,
    #  machine, name)
    entries = []
    if a.ips:
        ips = sus.ips_words(open(a.ips, "rb").read())

        def part(originals, what):
            """whether the file holds this part: all of its words or none (else it is not a patch this project builds)"""
            has = [a_ in ips for a_, _ in originals]
            if any(has) and not all(has):
                raise SystemExit("%s holds only part of the words of %s (main+%s)" % (
                    a.ips, what, ", main+".join("%x" % originals[i][0] for i, h in enumerate(has) if h)))
            return all(has)

        def unknown(a_, what):
            raise SystemExit("main+%x of %s holds %08x, not the %s this test knows" % (a_, a.ips, ips[a_], what))

        k_layout = k_code = k_frames = None
        if part(sus.LAYOUT_ORIGINAL, "layout text"):
            k_layout = factor_of(ips[sus.LAYOUT_ORIGINAL[0][0]])
            if k_layout is None:
                unknown(sus.LAYOUT_ORIGINAL[0][0], "layout-text factor")
            for (a_, _), word in zip(sus.LAYOUT_ORIGINAL[1:], (sus.FMUL_S8_S8_S9, sus.STP_S8_S8_X23_F8)):
                if ips[a_] != word:
                    unknown(a_, "layout-text word")
        if part(sus.CODE_ORIGINAL, "program-sized text"):
            k1, k0 = (factor_of(ips[a_]) for a_, _ in sus.CODE_ORIGINAL)
            if k1 is None or k1 != k0:
                raise SystemExit("main+%x and main+%x of %s must both load the same factor, not %s and %s" % (
                    sus.CODE_ORIGINAL[0][0], sus.CODE_ORIGINAL[1][0], a.ips, k1, k0))
            k_code = k1
        if part(sus.FRAME_ORIGINAL, "the frame words"):
            k_frames = k_code or k_layout or 1.0  # tools/set_ui_scale.py scales them with the factor of program-sized text
            for (a_, _), v in zip(sus.FRAME_ORIGINAL, sus.FRAME_VALUES):
                if ips[a_] != bits(f32(k_frames) * f32(v)):
                    unknown(a_, "frame word")
        origs = dict(sus.LAYOUT_ORIGINAL) | dict(sus.CODE_ORIGINAL) | dict(sus.FRAME_ORIGINAL)
        entries.append((k_layout, k_code, k_frames, machine([(a_, origs.get(a_), n) for a_, n in sorted(ips.items())]), os.path.basename(a.ips)))
    else:
        for n in STEPS:
            k = 1.0 + n / 16.0
            entries.append((k, k, k, machine(sus.scale_words(n * sus.STEP, frames=True)), "x%g" % k))
        entries.append((1.1875, 1.0625, 1.0625, machine(sus.scale_words(18.75, code_percent=6.25, frames=True)), "x1.1875 / x1.0625"))
    layout_entries = [e for e in entries if e[0]]
    code_entries = [e for e in entries if e[1]]
    frame_entries = [e for e in entries if e[2]]
    print("program as the patch leaves it: %s" % ", ".join(
        "%s (layout text x%s, program-sized text x%s%s)" % (e[4], e[0], e[1], ", frame x%g" % e[2] if e[2] else "") for e in entries))
    if a.ips and not (layout_entries or code_entries or frame_entries):
        print("nothing to test: the file holds no words of layout text, program-sized text or the frame")
        raise SystemExit(0)
    fails = 0

    # 1. the font copy
    cases = 0
    for font in FONTS:
        for flags in (0x00, 0x08, 0x01, 0x10, 0xFF):
            o = copy_font(orig, font, flags)
            for k, _, _, uc, name in layout_entries:
                cases += 1
                p = copy_font(uc, font, flags)
                if flags & 0x10:  # the game's own scaled path: the patched words are skipped, everything is as before
                    ok, why = o[0] == p[0] and o[1] == p[1] and o[2] == p[2] and o[3] == p[3], "state differs on the scaled path"
                else:
                    w = bytearray(PATTERN)
                    w[0xF8:0x100] = struct.pack("<I", bits(f32(font) * f32(k))) * 2
                    orig_w = bytearray(PATTERN)
                    orig_w[0xF8:0x100] = struct.pack("<ff", font, font)
                    same_regs = all(x == y for i, (x, y) in enumerate(zip(o[0], p[0])) if i not in SKIP_REGS)
                    ok = (o[3] and p[3] and same_regs and p[1] == bytes(w) and p[2] and o[2] and o[1] == bytes(orig_w))
                    why = "arrived %s/%s, registers %s, patched window %s, original window %s, pane %s/%s" % (
                        o[3], p[3], "same" if same_regs else "DIFFERENT", "as expected" if p[1] == bytes(w) else "DIFFERENT",
                        "as original" if o[1] == bytes(orig_w) else "DIFFERENT", o[2], p[2])
                if not ok:
                    fails += 1
                    if fails <= 8:
                        print("MISMATCH font copy: font %d flags %#x %s: %s" % (font, flags, name, why))
    print("font copy: %d cases, %d mismatches" % (cases, fails))
    fails1 = fails

    # 2. begin text on the windows the first part left (font x = y, flag clear)
    cases2 = fails2 = 0
    modes = range(16) if a.all else (0, 1, 2, 8, 9, 10, 11, 12)
    for font in FONTS:
        copy_font(orig, font, 0)  # the original program's window has to be prepared as well
        for k, _, _, uc, name in layout_entries:
            copy_font(uc, font, 0)
        for mode in modes:
            for flag_b in (0, 1):
                for flag_a in (0, 1):
                    o, oa = begin_text(orig, mode, flag_a, flag_b)
                    ruby = ruby_path(mode, flag_a, flag_b)
                    derived = sorted(CELL_FIELDS + ((0x88,) if ruby else ()))
                    eo = expected(font, 1.0, ruby)
                    orig_ok = oa and all(o[(off - LO) // 4] == eo[off] for off in derived)
                    for k, _, _, uc, name in layout_entries:
                        cases2 += 1
                        p, pa = begin_text(uc, mode, flag_a, flag_b)
                        ep = expected(font, k, ruby)
                        diffs = sorted(LO + 4 * i for i, (x, y) in enumerate(zip(o, p)) if x != y)
                        ok = orig_ok and pa and diffs == derived and all(p[(off - LO) // 4] == ep[off] for off in derived)
                        if not ok:
                            fails2 += 1
                            if fails2 <= 8:
                                print("MISMATCH begin text: font %d mode %d flags %d/%d %s: original %s, arrived %s, differing offsets %s, "
                                      "expected %s, patched values %s" % (
                                          font, mode, flag_a, flag_b, name, "ok" if orig_ok else "NOT as computed", pa,
                                          [hex(x) for x in diffs], [hex(x) for x in derived],
                                          ["%08x" % p[(off - LO) // 4] for off in derived]))
    print("begin text: %d cases, %d mismatches" % (cases2, fails2))

    # 3. the generic text size routine, for both states of the screen mode it asks about with resolution scaling
    cases3 = fails3 = 0
    low_res_factor = float(struct.unpack_from("<f", flat, LOW_RES_FACTOR)[0])  # what the routine uses for resolution scaling in the 720p mode
    sizes = ((30.0, 30.0), (26.0, 26.0), (54.6, 54.6), (31.5, 31.5), (35.08, 24.0), (88.0, 44.0))
    modes3 = range(16) if a.all else (0, 1, 2, 9, 10, 11, 12)
    for screen_mode in (0, 1):
        for uc in [orig] + [e[3] for e in entries]:
            uc.mem_write(BASE + MODE_GLOBAL, struct.pack("<I", screen_mode))
        for w, h in sizes:
            for mode in modes3:
                for flag_b in (0, 1):
                    for flag_a in (0, 1):
                        for res in (0, 1):
                            o, ob, oa = generic_size(orig, w, h, mode, flag_a, flag_b, res)
                            ruby = generic_ruby_path(mode, flag_a, flag_b)
                            derived = sorted(GENERIC_ALWAYS + (GENERIC_RUBY if ruby else ()))
                            low_res = res and screen_mode == 1  # resolution scaling in the 720p mode: both use the module's own factor
                            eo = expected_generic(w, h, low_res_factor if low_res else 1.0, ruby)
                            orig_ok = oa and all(o[(off - GLO) // 4] == eo[off] for off in derived)
                            for _, kc, _, uc, name in code_entries:
                                cases3 += 1
                                p, pb, pa = generic_size(uc, w, h, mode, flag_a, flag_b, res)
                                if low_res:
                                    ok = orig_ok and pa and p == o and pb == ob
                                else:
                                    ep = expected_generic(w, h, kc, ruby)
                                    diffs = sorted(GLO + 4 * i for i, (x, y) in enumerate(zip(o, p)) if x != y)
                                    ok = (orig_ok and pa and pb == ob and diffs == derived
                                          and all(p[(off - GLO) // 4] == ep[off] for off in derived))
                                if not ok:
                                    fails3 += 1
                                    if fails3 <= 8:
                                        print("MISMATCH generic size: size {%g, %g} mode %d flags %d/%d resolution flag %d screen mode %d %s: "
                                              "original %s, arrived %s" % (w, h, mode, flag_a, flag_b, res, screen_mode, name,
                                                                           "ok" if orig_ok else "NOT as computed", pa))
    print("generic size: %d cases, %d mismatches" % (cases3, fails3))

    # 4. the frame size getters of the message pop-up family: the frame grows by the factor, the 52 px per line stay
    cases4 = fails4 = 0
    for count in (0, 2, 5):
        for n in (-1, 0, 1, 2, 3, 4):
            for entry, ret in ((WIDTH_GETTER, WIDTH_RET), (HEIGHT_GETTER, HEIGHT_RET)):
                o = frame_getter(orig, entry, ret, n, count)
                base = FRAME_BASE[entry]
                special = entry == WIDTH_GETTER and n == 3
                eo = bits(FRAME_SPECIAL if special else f32(52.0 * frame_lines(entry, n, count)) + f32(base))
                orig_ok = o[2] and o[1] == eo and o[0] == bits(644.0 if entry == WIDTH_GETTER else 648.0)
                for i_, (_, _, kf, uc, name) in enumerate(frame_entries, start=1):
                    cases4 += 1
                    p = frame_getter(uc, entry, ret, n, count, machine=i_)
                    ep = eo if special else bits(f32(52.0 * frame_lines(entry, n, count)) + f32(f32(kf) * f32(base)))
                    ok = orig_ok and p[2] and p[1] == ep and p[0] == o[0]
                    if not ok:
                        fails4 += 1
                        if fails4 <= 8:
                            print("MISMATCH frame getter %s: lines %d count %d %s: original %s (%08x, want %08x), patched %08x (want %08x), arrived %s" % (
                                "width" if entry == WIDTH_GETTER else "height", n, count, name, "ok" if orig_ok else "NOT as computed", o[1], eo, p[1], ep, p[2]))
    if frame_entries:
        print("frame getters: %d cases, %d mismatches" % (cases4, fails4))
    else:
        print("frame getters: skipped (no frame words in the patch)")
    raise SystemExit(1 if fails1 or fails2 or fails3 or fails4 else 0)


if __name__ == "__main__":
    main()
