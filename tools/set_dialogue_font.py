"""Set the dialogue font size of Fire Emblem: Three Houses (update 1.2.0) for your Eden install.

The game builds its dialogue windows with an integer font size (original 40, drawn 1.05 times larger in the European
languages). This script builds the two-instruction mod with tools/make_patch.py for the wanted size, puts it in
dist/<name>/ and installs it into Eden, replacing any other dialogue-font mod made by this script.

    py -I set_dialogue_font.py PERCENT          example: 15  (0 removes the mod, i.e. restores the original size)
    py -I set_dialogue_font.py --size N         the integer size itself: 40 is the original, 46 is +15 %
    options: --eden-dir DIR (default %APPDATA%\\eden\\load)   --build-only

Sizes are whole numbers, so percentages come in steps of 2.5 %: 44 = +10 %, 46 = +15 %, 48 = +20 %, 50 = +25 %, 52 = +30 %.
The game reads the size when it builds the dialogue windows, so it has to be started again after a change.

Line spacing (included for sizes above 40): the game puts each line 12 px below the previous line's cell, so with bigger
text the third line of a full page ran under the lower border of the box (seen at +25 % and +30 %). The mod therefore
rewrites the Latin branch of the label-drawing routine main+0x5ee304 so that the extra spacing is min(12, 54 - cell):
unchanged for the original size and everything smaller, and for bigger sizes the line pitch stays 54 px. That keeps
three lines inside the box up to about +45 %.

The dialogue does not wrap by itself, so long lines also get wider and from about +15 % on the longest of them reach
the frame of the portrait at the right of the box; tools/line_reach.py counts them per size.

The dialogue text further left (--shift PX; only with the line pitch fix, so only for sizes above 40): the game starts
Latin dialogue text about 135 px away from the left edge of the box's parchment (the ink begins at x = 387 of 1920 in
1080p), room that long lines cannot use. The shifted variant of the fix lays out its Latin part anew and gives the
dialogue labels (font size above 40) the x offset -(2 + PX) in place of the game's -2. Every other label of that family
keeps the game's offset, and other languages are not touched at all. The number counts the pixels of whatever the game
is drawing at the time, 1080p docked and 720p handheld, where it is half again as much of the screen.

With the UI scale mod of tools/set_ui_scale.py installed (its part for program-sized text scales the dialogue too), a
percentage gives the size that keeps that percentage: 52 without the scale, 44 with x1.1875, both +30 %."""
import argparse
import os
import re
import shutil
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I leaves the script's folder out of the path
import set_ui_scale  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TITLE_ID = "010055D009F78000"
ORIGINAL = 40
LATIN_FACTOR = 1.05
PREFIX = "FE3H-dialogue-font"
PITCH = 54.0  # px: the game's line pitch at the original size (cell 42 + 12 px extra spacing)

# (address, original word, new word) in main+0x5ee2e0 (the label-draw routine; its code continues at main+0x5ee304).
# The extra line spacing exists twice: the float kept in the label window at +0x294 (third float argument of the measuring
# layout call main+0x389d60: line pitch = cell + that value) and the second float argument of the size call main+0x389a10
# (stored by it as text+0x58; the command-building layout main+0x38b970 advances lines by cell + text+0x58). In the
# original both come from the same constants (20.0 for CJK, 12.0 for Latin). The edits compress the CJK checks to the same
# decisions, keep 54.0 in s4 and 12.0 in s5 on every path to the Latin block (the direct Latin entry from main+0x5ee394 goes
# through a small trampoline at main+0x5ee3d0), compute spacing = min(12, 54 - cell) and store it to +0x294, and reload it
# into s1 right before the size call (the dead slot main+0x5ee414 and the merged size store make room).
PITCH_FIX = [
    (0x5EE394, 0x340002C9, 0x340001E9), (0x5EE3A0, 0x340003C9, 0x52A84B0A), (0x5EE3A4, 0x34000068, 0x1E270144),
    (0x5EE3A8, 0x3942B80A, 0x1E251005), (0x5EE3AC, 0x3400020A, 0x34000369), (0x5EE3B4, 0x54000320, 0x540001C3),
    (0x5EE3B8, 0x34000068, 0x71002D3F), (0x5EE3BC, 0x3942B80A, 0x54000188), (0x5EE3C0, 0x3400016A, 0x340002C8),
    (0x5EE3C4, 0x71002D3F, 0x3942B80A), (0x5EE3C8, 0x54000280, 0x3500028A), (0x5EE3CC, 0x340000C8, 0x14000008),
    (0x5EE3D0, 0x7100293F, 0x52A84B0A), (0x5EE3D4, 0x540000C1, 0x1E270144), (0x5EE3D8, 0x3942B808, 0x1E251005),
    (0x5EE3DC, 0x350001E8, 0x14000004), (0x5EE3F4, 0x52A82808, 0x1E210842), (0x5EE3F8, 0xB9029668, 0x1E223881),
    (0x5EE3FC, 0x1E210842, 0x1E255821), (0x5EE400, 0x1E301001, 0xBD029661), (0x5EE404, 0x1E212800, 0x1E301001),
    (0x5EE408, 0x1E35D001, 0x1E212800), (0x5EE40C, 0x1E212861, 0x1E35D001), (0x5EE410, 0x2D0106C0, 0x1E212861),
    (0x5EE414, 0x1E251001, 0x2D0106C0), (0x5EE418, 0xBD0002C2, 0x2D000AC2), (0x5EE41C, 0xBD0006C2, 0xBD429661),
]
PITCH_WORD = 0x5EE3D0  # one of the two places the fix loads its constant (`movz w10, #high half, lsl #16` of the line pitch)
# (address, destination register, what it does) of the two instructions that load the label font size: `movz w<reg>, #size`
SIZE_WORDS = ((0x478A30, 8, "event-scene text window constructor main+0x4789d0: label font size %d -> %d"),
              (0x47AB98, 26, "composite text window constructor main+0x47aaf0: label font size %d -> %d (both of its text labels)"))


def size_word(reg, size):
    """the instruction word that loads a font size into w<reg>: movz w<reg>, #size"""
    return 0x52800000 | (size << 5) | reg


def pitch_word(base):
    """the instruction word that loads `base` into w10: the instruction holds the high half of the float, so the value is
    the nearest float with a zero low half (54.0 itself is one)"""
    b = struct.unpack("<I", struct.pack("<f", base))[0]
    return 0x52A0000A | (((b + 0x8000) & 0xFFFF0000) >> 16) << 5


def pitch_fix(base=PITCH):
    """PITCH_FIX with the line pitch it keeps set to `base` px (the constant is loaded on two paths)"""
    return [(a_, o, pitch_word(base) if n == pitch_word(PITCH) else n) for a_, o, n in PITCH_FIX]


# ---- the dialogue text further left: --shift PX ----
# Where the text begins (read in the label-draw routine). Its x is the window's own position (+0x2c) plus the label's
# integer offset (+0x280, 239 by the label's constructor) plus what the virtual method in slot 0x1d0 returns (172 px on
# pages without a speaker, the "planetext" of main+0x47b140; 0 otherwise), and for Latin text the game then adds -2.0
# (`fmov s1, #-2.0` at main+0x5ee400): 386, so the ink begins at x = 387. That constant is the lever: it is shared by
# every Latin label the routine draws, so the shifted variant of the line pitch fix makes it depend on the label: 2 px to
# the left as the game has it, or 2 + shift px when the label's font size (+0x290) is above 40, which after the size
# words is the dialogue alone (the family's other labels are 34 and 40). CJK never runs this part.
# (The line spacing cannot tell the dialogue from the other labels: under the UI scale mod a size-40 label no longer
# gets 12 px either.)
# The three dead slots the fix leaves at main+0x5ee3e0..0x5ee3e8 are not enough for the test, so the variant re-lays
# the part out: the CJK checks move up three slots (same decisions), the two constant setups and the trampoline of the
# fix become one header at the start of the Latin block, and that block then runs from main+0x5ee3c4 to main+0x5ee414.
# From main+0x5ee418 on every language meets again, as with the fix.
SHIFT_FIRST, SHIFT_LAST = 0x5EE3C4, 0x5EE414       # the Latin block of the shifted variant, first and last instruction
SHIFT_PITCH_WORD = 0x5EE3C4                        # where it loads the line pitch (`movz w10, #high half, lsl #16`)
SHIFT_LOW, SHIFT_HIGH = 0x5EE3D8, 0x5EE3DC         # `movz w12` / `movk w12, lsl #16`: the bits of the dialogue's x offset
LO, HI, GT = 0x3, 0x8, 0xC                         # condition codes
# the original words of main+0x5ee394..main+0x5ee41c: those of the fix, and the six instructions between that it leaves alone
ROUTINE_ORIGINALS = dict((a_, o) for a_, o, n in PITCH_FIX)
ROUTINE_ORIGINALS.update({0x5EE3B0: 0x7100253F, 0x5EE3E0: 0x14000003, 0x5EE3E4: 0x7100293F, 0x5EE3E8: 0x54000180, 0x5EE3EC: 0xB0003648, 0x5EE3F0: 0xBD4E4D01})
ROUTINE_FIRST, ROUTINE_LAST = 0x5EE394, 0x5EE41C   # the span of the routine the fix and the variant change


def bits(v):
    """the 32-bit word of a float"""
    return struct.unpack("<I", struct.pack("<f", v))[0]


def unbits(b):
    return struct.unpack("<f", struct.pack("<I", b))[0]


LATIN_X = bits(2.0)  # how far left the game starts Latin text (`fmov s1, #-2.0`, then fadd); the variant subtracts, so positive
assert LATIN_X == 0x40000000 and (LATIN_X & 0xFFFF) == 0


def check_shift(shift):
    """the shift as a number of px the routine holds exactly: a multiple of 1/16 px above 0 and below 256, or stop"""
    if not 0 < shift < 256 or abs(shift * 16 - round(shift * 16)) > 1e-9:
        raise SystemExit("--shift must be above 0 and below 256 px, in whole pixels or a fraction of them in sixteenths")
    return shift


# instruction words of the variant (checked against the disassembler by check_shift_encodings)
_b = lambda pc, to: 0x14000000 | (((to - pc) >> 2) & 0x3FFFFFF)
_bcond = lambda pc, to, cond: 0x54000000 | cond | ((((to - pc) >> 2) & 0x7FFFF) << 5)
_cbz = lambda pc, to, reg, nz=False: 0x34000000 | (0x01000000 if nz else 0) | ((((to - pc) >> 2) & 0x7FFFF) << 5) | reg
_cmp = lambda reg, imm: 0x7100001F | (imm << 10) | (reg << 5)
_csel = lambda rd, rn, rm, cond: 0x1A800000 | (rm << 16) | (cond << 12) | (rn << 5) | rd
_movz = lambda rd, imm, shift=0: 0x52800000 | ((shift // 16) << 21) | (imm << 5) | rd
_movk = lambda rd, imm, shift=0: 0x72800000 | ((shift // 16) << 21) | (imm << 5) | rd
_ldr_w = lambda rt, rn, off: 0xB9400000 | ((off // 4) << 10) | (rn << 5) | rt
_fsub = lambda rd, rn, rm: 0x1E203800 | (rm << 16) | (rn << 5) | rd
_fmov_s_w = lambda rd, rn: 0x1E270000 | (rn << 5) | rd
_adrp = lambda pc, page, rd: 0x90000000 | (((page - (pc & ~0xFFF)) >> 12) & 3) << 29 | ((((page - (pc & ~0xFFF)) >> 14) & 0x7FFFF) << 5) | rd


def shifted_fix(base, shift):
    """[(address, original word, new word)] of the shifted variant of the line pitch fix: it keeps the pitch at `base` px as
    the fix does and starts the dialogue's text `shift` px further left (see the note above the constants)"""
    off = bits(2.0 + check_shift(shift))
    new = [
        (0x5EE394, _cbz(0x5EE394, SHIFT_FIRST, 9)),                 # [0xae] set: Latin, straight to the block
        (0x5EE3A0, _cbz(0x5EE3A0, 0x5EE418, 9)),                   # the CJK checks, three slots up (same decisions)
        (0x5EE3A4, _cmp(9, 9)), (0x5EE3A8, _bcond(0x5EE3A8, SHIFT_FIRST, LO)),
        (0x5EE3AC, _cmp(9, 11)), (0x5EE3B0, _bcond(0x5EE3B0, SHIFT_FIRST, HI)),
        (0x5EE3B4, _cbz(0x5EE3B4, 0x5EE418, 8)), (0x5EE3B8, 0x3942B80A), (0x5EE3BC, _cbz(0x5EE3BC, 0x5EE418, 10, nz=True)),
        (0x5EE3C0, _b(0x5EE3C0, SHIFT_FIRST)),
        (0x5EE3C4, pitch_word(base)), (0x5EE3C8, 0x1E270144), (0x5EE3CC, 0x1E251005),   # the constants, once, for every Latin path
        (0x5EE3D0, _ldr_w(11, 19, 0x290)), (0x5EE3D4, _cmp(11, ORIGINAL)),               # the label's font size against 40
        (0x5EE3D8, _movz(12, off & 0xFFFF)), (0x5EE3DC, _movk(12, off >> 16, 16)),        # 2 + shift
        (0x5EE3E0, _movz(13, LATIN_X >> 16, 16)), (0x5EE3E4, _csel(12, 12, 13, GT)),      # or the game's 2 px
        (0x5EE3E8, _adrp(0x5EE3E8, 0xCB7000, 8)), (0x5EE3EC, 0xBD4E4D01), (0x5EE3F0, 0x1E210842),
        (0x5EE3F4, 0x1E223881), (0x5EE3F8, 0x1E255821), (0x5EE3FC, 0xBD029661),          # cell, spacing min(12, base - cell)
        (0x5EE400, _fmov_s_w(6, 12)), (0x5EE404, _fsub(0, 0, 6)),                        # x - 2, or x - (2 + shift)
        (0x5EE408, 0x1E35D001), (0x5EE40C, 0x1E212861), (0x5EE410, 0x2D0106C0),          # y - 15, the position stored
        (SHIFT_LAST, _b(SHIFT_LAST, 0x5EE418)),                                          # on to the part every language shares
        (0x5EE418, 0x2D000AC2), (0x5EE41C, 0xBD429661),
    ]
    assert [a_ for a_, _ in new] == sorted(set(a_ for a_, _ in new)) and new[0][0] == 0x5EE394 and new[-1][0] == ROUTINE_LAST
    return [(a_, ROUTINE_ORIGINALS[a_], n) for a_, n in new]


def _numbers(s):
    """an operand list with every immediate written the same way, whatever form the disassembler picks (9 or 0x9, 12.0 or 12.00000000)"""
    return re.sub(r"#(-?(?:0x[0-9a-f]+|\d+\.?\d*))", lambda m: "#" + (repr(float(m.group(1))) if "." in m.group(1) else str(int(m.group(1), 16 if "x" in m.group(1) else 10))), s)


def check_shift_encodings(fix):
    """every instruction of a shifted fix against the disassembler: that the words mean what their lines say"""
    try:
        import capstone
    except ImportError:
        return
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
    words = dict((a_, n) for a_, _, n in fix)
    expect = {0x5EE394: "cbz w9, #0x5ee3c4", 0x5EE3A0: "cbz w9, #0x5ee418", 0x5EE3A4: "cmp w9, #9",       # the CJK checks
              0x5EE3A8: "b.lo #0x5ee3c4", 0x5EE3AC: "cmp w9, #11", 0x5EE3B0: "b.hi #0x5ee3c4", 0x5EE3B4: "cbz w8, #0x5ee418",
              0x5EE3B8: "ldrb w10, [x0, #0xae]", 0x5EE3BC: "cbnz w10, #0x5ee418", 0x5EE3C0: "b #0x5ee3c4",
              0x5EE3C8: "fmov s4, w10", 0x5EE3CC: "fmov s5, #12.0",                                   # the constants
              0x5EE3D0: "ldr w11, [x19, #0x290]", 0x5EE3D4: "cmp w11, #40",                            # the dialogue test
              0x5EE3E4: "csel w12, w12, w13, gt",                                                     # the game's -2.0 or the dialogue's
              0x5EE3E8: "adrp x8, #0xcb7000", 0x5EE3EC: "ldr s1, [x8, #0xe4c]", 0x5EE3F0: "fmul s2, s2, s1",
              0x5EE3F4: "fsub s1, s4, s2", 0x5EE3F8: "fmin s1, s1, s5", 0x5EE3FC: "str s1, [x19, #0x294]",
              0x5EE400: "fmov s6, w12", 0x5EE404: "fsub s0, s0, s6", 0x5EE408: "fmov s1, #-15.0",
              0x5EE40C: "fadd s1, s3, s1", 0x5EE410: "stp s0, s1, [x22, #8]", SHIFT_LAST: "b #0x5ee418",
              0x5EE418: "stp s2, s2, [x22]", 0x5EE41C: "ldr s1, [x19, #0x294]"}
    bad = []
    for a_, _, n in fix:
        if a_ in (SHIFT_PITCH_WORD, SHIFT_LOW, SHIFT_HIGH, 0x5EE3E0):
            continue  # the disassembler shows these as `mov w10, #0x42580000` and the like: their fields are compared below
        y = next(md.disasm(struct.pack("<I", n), a_), None)
        want = expect.get(a_)
        if y is None or want is None or _numbers("%s %s" % (y.mnemonic, y.op_str)) != _numbers(want):
            bad.append("main+%x: %08x reads as %s %s, expected %s" % (a_, n, y.mnemonic if y else "?", y.op_str if y else "", want))
    if len(expect) != len(fix) - 4:
        bad.append("%d instructions expected, %d in the fix" % (len(expect) + 4, len(fix)))
    base, off = next(n for a_, _, n in fix if a_ == SHIFT_PITCH_WORD), next(n for a_, _, n in fix if a_ == SHIFT_LOW)
    off = ((next(n for a_, _, n in fix if a_ == SHIFT_HIGH) >> 5) & 0xFFFF) << 16 | ((off >> 5) & 0xFFFF)
    for a_, kind, want in ((SHIFT_PITCH_WORD, 0x52A0000A, pitch_word(unbits(((base >> 5) & 0xFFFF) << 16))),
                           (SHIFT_LOW, 0x5280000C, _movz(12, off & 0xFFFF)), (SHIFT_HIGH, 0x72A0000C, _movk(12, off >> 16, 16)),
                           (0x5EE3E0, 0x52A0000D, _movz(13, bits(2.0) >> 16, 16))):    # the game's own 2 px, from the conversion of the machine
        if (words[a_] & 0xFFE0001F) != kind or words[a_] != want:
            bad.append("main+%x: %08x is not the constant instruction it should be (%08x)" % (a_, words[a_], want))
    if bad:
        raise SystemExit("instruction encoding check failed:\n  " + "\n  ".join(bad))


def dialogue_words(size, ui_scale=1.0, pitch=True, shift=0.0):
    """[(address, original word, new word, what it does)] of the dialogue mod for a label font size, under the factor of
    the UI scale mod's part for program-sized text (1.0 without it): the two size instructions and, when the dialogue is drawn
    bigger than the original, the line pitch fix (aiming at 54 / factor px before the factor), in its shifted variant when
    `shift` is given: then the dialogue's text also starts `shift` px further left."""
    words = [(a_, size_word(r, ORIGINAL), size_word(r, size), what % (ORIGINAL, size)) for a_, r, what in SIZE_WORDS]
    if size * ui_scale > ORIGINAL and pitch:
        base = PITCH / ui_scale
        fix = shifted_fix(base, check_shift(shift)) if shift else pitch_fix(base)
        what = "line pitch fix in the label-drawing routine main+0x5ee2e0, part %d of %d (extra line spacing min(12, %g - cell))" \
            + ("" if not shift else "; with it, the dialogue's text starts %g px further left" % shift)
        changed = [(a_, o, n) for a_, o, n in fix if o != n]
        words += [(a_, o, n, what % (k + 1, len(changed), base)) for k, (a_, o, n) in enumerate(changed)]
    return words


def fix_of(ips):
    """what the dialogue part of a patch file ({main+address: word}) holds: None when it changes nothing in the label-draw
    routine; otherwise (shift, base, [(address, original word, new word)]): the line pitch fix as this project builds it for
    the line pitch `base` its constant word loads, in its shifted variant (with the offset `shift` its words hold) or as it is"""
    if not [a_ for a_ in ips if ROUTINE_FIRST <= a_ <= ROUTINE_LAST]:
        return None
    w = ips.get(SHIFT_PITCH_WORD, 0)
    if (w & 0xFFE0001F) == 0x52A0000A:  # the shifted variant: its line pitch constant sits at main+0x5ee3c4
        lo, hi = ips.get(SHIFT_LOW, 0), ips.get(SHIFT_HIGH, 0)
        if (lo & 0xFFE0001F) != 0x5280000C or (hi & 0xFFE0001F) != 0x72A0000C:
            raise SystemExit("main+%x and main+%x of the patch file must hold `movz w12, #N` and `movk w12, #N, lsl #16`, the dialogue's x offset"
                             % (SHIFT_LOW, SHIFT_HIGH))
        base, shift = unbits(((w >> 5) & 0xFFFF) << 16), unbits((((hi >> 5) & 0xFFFF) << 16) | ((lo >> 5) & 0xFFFF)) - 2.0
        fix = shifted_fix(base, shift)
        check_shift_encodings(fix)
        return shift, base, fix
    w = ips.get(PITCH_WORD, 0)
    if (w & 0xFFE0001F) == 0x52A0000A:  # the fix itself: `movz w10, #imm16, lsl #16` at main+0x5ee3d0
        base = unbits(((w >> 5) & 0xFFFF) << 16)
        return 0.0, base, pitch_fix(base)
    raise SystemExit("the patch file holds only part of the dialogue part of the mod: main+%x holds %08x, not the pitch constant instruction" % (PITCH_WORD, w))


def check_fix_words(ips, fix, what="the patch file"):
    """that a patch file holds a fix exactly as this project builds it: every word that differs from the program is there with
    its value, and nothing else in the routine is changed"""
    want = dict((a_, n) for a_, o, n in fix if o != n)
    wrong = ["main+%x holds %s, expected %08x" % (a_, "%08x" % ips[a_] if a_ in ips else "nothing", n) for a_, n in sorted(want.items()) if ips.get(a_) != n]
    extra = ["main+%x is changed and is not part of it" % a_ for a_ in sorted(ips) if ROUTINE_FIRST <= a_ <= ROUTINE_LAST and a_ not in want]
    if wrong or extra:
        raise SystemExit("%s does not hold the dialogue part of the mod as this project builds it:\n  %s" % (what, "\n  ".join(wrong + extra)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("percent", nargs="?", type=float, help="bigger than the original, in percent; 0 restores the original")
    ap.add_argument("--size", type=int, help="integer font size instead of a percentage")
    ap.add_argument("--eden-dir", default=os.path.join(os.environ.get("APPDATA", ""), "eden", "load"), help="the emulator's mod folder")
    ap.add_argument("--ui-scale", type=float, help="the factor the installed scale draws the dialogue with, instead of looking it up in the mod folder (1 = none; what a release build uses)")
    ap.add_argument("--build-only", action="store_true", help="only write dist/<name>, do not touch the emulator's folders")
    ap.add_argument("--quiet", action="store_true", help="do not list every edited instruction")
    ap.add_argument("--show", help="passed to make_patch.py: print the patched disassembly of main+LO..main+HI")
    ap.add_argument("--no-pitch-fix", action="store_true", help="leave the line spacing alone (the game's own behaviour; then only about +15 %% keeps three lines in the box)")
    ap.add_argument("--shift", type=float, default=0.0, help="start the dialogue text this many px further left, in the unused room before the portrait (with the line pitch fix; a size above 40)")
    a = ap.parse_args()
    if a.size is None and a.percent is None:
        ap.error("give a percentage or --size")
    ui_scale = a.ui_scale if a.ui_scale is not None else set_ui_scale.installed_factor(a.eden_dir)  # the installed UI scale mod scales the dialogue too
    if not 1.0 <= ui_scale < 4.0:
        raise SystemExit("--ui-scale must be a factor of at least 1 (1.125 = +12.5 %, 1.1875 = +18.75 %)")
    size = a.size if a.size is not None else int(round(ORIGINAL * (1.0 + a.percent / 100.0) / ui_scale))
    if not ORIGINAL <= size <= 58:
        raise SystemExit("size %d is outside %d..58 (58 is about +45 %%, the most that keeps three lines in the box)" % (size, ORIGINAL))
    if a.shift:
        check_shift(a.shift)
        if a.no_pitch_fix:
            raise SystemExit("--shift is part of the line pitch fix: drop --no-pitch-fix")
        if size <= ORIGINAL:
            raise SystemExit("--shift tells the dialogue's labels apart by a font size above %d, and this size is %d" % (ORIGINAL, size))
    cell = size * LATIN_FACTOR * ui_scale  # px: what is drawn
    load_dir = os.path.join(a.eden_dir, TITLE_ID)
    combined = [d for d in (os.listdir(load_dir) if os.path.isdir(load_dir) else []) if d.startswith(set_ui_scale.MERGED_PREFIX)]
    if combined and not a.build_only:
        raise SystemExit("The combined mod %s is installed, and it holds the dialogue together with the UI scale. Change or remove it with "
                         "set-bigger-text.cmd (0 removes it)." % ", ".join(combined))
    # what is installed now: other dialogue mods
    installed = [d for d in (os.listdir(load_dir) if os.path.isdir(load_dir) else []) if d.startswith(PREFIX)]
    if size * ui_scale <= ORIGINAL:
        if not a.build_only:
            for d in installed:
                shutil.rmtree(os.path.join(load_dir, d))
        print(("Would remove " if a.build_only else "Removed ") + (", ".join(installed) or "nothing")
              + " (the game draws the dialogue at its original size again).")
        return
    pct = (cell / (ORIGINAL * LATIN_FACTOR) - 1.0) * 100.0
    bigger = size * ui_scale > ORIGINAL  # drawn bigger than the original: the pitch fix belongs in
    name = "%s-size%d" % (PREFIX, size) + ("-shift%g" % a.shift if a.shift else "")
    out = os.path.join(ROOT, "dist", name)
    edits = ["main+0x%x:%08x:%08x:%s" % (addr, new, old, what) for addr, old, new, what in dialogue_words(size, ui_scale, pitch=not a.no_pitch_fix, shift=a.shift)]
    cmd = [sys.executable, "-I", os.path.join(HERE, "make_patch.py"), "--main", os.path.join(ROOT, "extract", "exefs_update", "main"),
           "--out", out, "--title", "Dialogue text %+.1f percent (size %d)" % (pct, size), "--force"] + edits
    if a.show:
        cmd += ["--show", a.show]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL if a.quiet else None)
    if a.no_pitch_fix:
        pitch = cell + 12
        note = "line spacing left as the game has it (pitch %.1f px): three lines stay in the box only up to about +15 %%." % pitch
    else:
        note = "line pitch %.0f px (as at the original size), so three lines stay in the box." % PITCH
    print("Font size %d = %+.1f %%: cells of %.1f px instead of %.1f px; %s" % (size, pct, cell, ORIGINAL * LATIN_FACTOR, note))
    if a.shift:
        print("The dialogue's text starts %g px further left (ink at x = %g instead of 387 in 1080p); every other label and language as before." % (a.shift, 387 - a.shift))
    if ui_scale != 1.0:
        print("(Size %d is drawn x%g by the installed UI scale mod.)" % (size, ui_scale))
    if bigger:
        print("The dialogue does not wrap by itself, so long lines reach further right at this size (tools/line_reach.py counts them).")
    if a.build_only:
        return
    if not os.path.isdir(load_dir):
        raise SystemExit("Eden's mod folder for the game was not found: %s (use --eden-dir)" % load_dir)
    for d in installed:
        if d != name:
            shutil.rmtree(os.path.join(load_dir, d))
    dst = os.path.join(load_dir, name)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(os.path.join(out, "mod"), dst)
    print("Installed in Eden: %s" % dst)
    print("Start the game again to see it.")


if __name__ == "__main__":
    main()
