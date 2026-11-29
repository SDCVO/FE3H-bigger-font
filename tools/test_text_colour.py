"""Emulation test for the text colour mod of tools/set_text_colour.py and of a built patch file.

    py -I test_text_colour.py [--main FILE] [--ips FILE]

In an ARM64 emulator (unicorn), on the original program and with the colour words applied:
  1. the option routine that six windows share (main+0x5c5950), from the instruction after its last call before its text
     call (main+0x5c5c04) up to that call (main+0x5c5c5c), for the fourth arguments the other five windows pass (0 and 1) and
     both selection states: every register must be as on the original program, so those windows still get colour 46;
  2. the same for the argument the Yes / No window passes then (main+0x5eee60, main+0x5eee8c): only w2, the colour, differs,
     and it is the new index; the opacity (w6) is the full one;
  3. the two dialogue constructors (main+0x478a24..main+0x478a30, main+0x47ab70..main+0x47ab74 and main+0x47ab94): the colour
     they store is the new index, and the 40 stored above it is unchanged;
  4. the question's colour word (main+0x5eede0) loads the same index as the options;
  5. the notice pop-up's draw routine (main+0x5ee770), from main+0x5ee8f4 up to its text call (main+0x5ee984), for a text of
     one line and one with a line break: only w2, the colour, differs;
  6. the dialogue choice loop (main+0x47bad0), from its colour words (main+0x47bc88) up to its begin-text call (main+0x47bd3c),
     for every row of a list of three, scrolled and not, highlighted and not: a row that is not highlighted gets the new
     colour and nothing else differs; a highlighted row gets the two words of --choices-highlight, or exactly the game's
     colours (w2 = 197, w4 = 198) when there are none;
  7. the tutorial panel's two page routines (main+0x5f93a0 and main+0x5f99f0): each one's stack set-up is run first (it only
     stores constants), then the instructions up to each of its text calls: the title and the explaining text of the first
     page, the text of the second and the page counter of both. Only w2, the colour, differs (and w23, where the first page
     keeps it), and it is the index of the tutorial words; where the words were left out nothing differs.
Without --ips the words are those the tool builds for several settings; with --ips they are those of the file, on the program
as the file leaves it (other words in the file, from other mods, are applied too and not judged)."""
import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I leaves the script's folder out of the path
import nso_tools  # noqa: E402
import set_text_colour as stc  # noqa: E402
import set_ui_scale as sus  # noqa: E402

BASE, STACK, OBJ, STRING = 0x10000000, 0x20000000, 0x30000000, 0x31000000  # the program, its stack, a window object, an option string
PARTS, STRINGS = 0x33000000, 0x34000000  # the choice parts and the choice strings of a list
SP = STACK + 0x8000
OPTION_FROM, OPTION_CALL = 0x5C5C04, 0x5C5C5C  # the option routine: after its last call before the text call, and that call
LABEL = ((0x478A24, 0x478A30), (0x47AB70, 0x47AB74), (0x47AB94, 0x47AB98))  # the dialogue constructors: the label window's store, the composite window's load, its `movk` of the 40
DIALOGUE = tuple((a_, o) for a_, _, o, _ in stc.DIALOGUE_WORDS)
QUESTION = (stc.YESNO_QUESTION,)
OPTIONS = stc.OPTION_FLAGS + stc.OPTION_ROUTINE
POPUP_FROM, POPUP_CALL = 0x5EE8F4, 0x5EE984  # the notice pop-up: after its last call before the text call, and that call
CHOICE_LOOP, CHOICE_CALL = 0x47BC88, 0x47BD3C  # the dialogue choice loop: its colour words, and its begin-text call
POSITIONS = ((794.0, 580.0, 374.0), (983.0, 580.0, 384.0), (0.0, 0.0, 770.0))  # x, y, width of an option box
ROWS = (0, 1, 2, 3)  # rows of a list that shows three
# the tutorial panel's page routines: where each one's stack set-up ends (the instruction before it first needs its object)
TUT_SETUP_END = {0x5F93A0: 0x5F9670, 0x5F99F0: 0x5F9AF8}
# (page routine, where the run up to a text call starts, that call, what it draws, which tutorial word is its colour)
TUT_CALLS = ((0x5F93A0, 0x5F97F0, 0x5F9834, "the title", 0), (0x5F93A0, 0x5F9870, 0x5F98A8, "the explaining text", 0),
             (0x5F93A0, 0x5F997C, 0x5F99C8, "the page counter of the first page", 1), (0x5F99F0, 0x5F9C74, 0x5F9CA8, "the text of the second page", 2),
             (0x5F99F0, 0x5F9D40, 0x5F9D88, "the page counter of the second page", 3))
TUTORIAL = tuple((a_, o) for a_, _, o, _ in stc.TUTORIAL)
# (dialogue, Yes / No, notice pop-up, choices, highlighted choice, tutorial panel)
BUILDS = ((136, 136, 136, 136, 0, 136), (137, 136, 137, 137, 0, 137), (136, 137, 0, 140, 0, 0), (8, 140, 46, 8, 0, 140), (8, 47, 0, 46, 137, 46), (0, 136, 0, 0, 0, 0),
          (136, 0, 136, 0, 0, 0), (0, 0, 0, 136, 136, 0), (0, 0, 0, 0, 0, 136), (137, 137, 137, 137, 137, 137))


def regs_read(uc, R):
    return ([uc.reg_read(getattr(R, "UC_ARM64_REG_X%d" % r)) for r in range(31)]
            + [uc.reg_read(getattr(R, "UC_ARM64_REG_S%d" % r)) for r in range(32)])


def regs_zero(uc, R):
    for r in range(31):
        uc.reg_write(getattr(R, "UC_ARM64_REG_X%d" % r), 0)
    for r in range(32):
        uc.reg_write(getattr(R, "UC_ARM64_REG_S%d" % r), 0)
    uc.reg_write(R.UC_ARM64_REG_SP, SP)


def option_call(uc, R, flag, selected, x, y, w):
    """the registers at the option routine's text call for a fourth argument of `flag`: x20 is the string, w19 the selection,
    w21 the argument and w22 -1 there, s8 is 0.0, and the stack holds the box's position"""
    regs_zero(uc, R)
    uc.mem_write(STACK, bytes(0x10000))
    uc.reg_write(R.UC_ARM64_REG_X20, STRING)
    uc.reg_write(R.UC_ARM64_REG_X19, selected)
    uc.reg_write(R.UC_ARM64_REG_X21, flag)
    uc.reg_write(R.UC_ARM64_REG_X22, 0xFFFFFFFF)
    for off, v in ((0x44, x), (0x48, y), (0x4C, w)):
        uc.mem_write(SP + off, struct.pack("<f", v))
    uc.emu_start(BASE + OPTION_FROM, BASE + OPTION_CALL)
    return regs_read(uc, R)


def label_stores(uc, R):
    """what the dialogue constructors make of the colour: (the word they store at +0x288 of a label window, the word above
    it, the composite window's register after the `movk` of the 40, and before it)"""
    regs_zero(uc, R)
    uc.mem_write(OBJ, bytes(0x1000))
    uc.reg_write(R.UC_ARM64_REG_X19, OBJ)
    uc.emu_start(BASE + LABEL[0][0], BASE + LABEL[0][1])
    pair = struct.unpack("<II", uc.mem_read(OBJ + 0x288, 8))
    regs_zero(uc, R)
    uc.emu_start(BASE + LABEL[1][0], BASE + LABEL[1][1])
    low = uc.reg_read(R.UC_ARM64_REG_X25)
    uc.emu_start(BASE + LABEL[2][0], BASE + LABEL[2][1])
    return pair + (uc.reg_read(R.UC_ARM64_REG_X25), low)


def popup_call(uc, R, break_line):
    """the registers at the notice pop-up's text call (x19 = a pop-up object whose text is 30 px; with `break_line` its
    text holds a line break)"""
    regs_zero(uc, R)
    uc.mem_write(OBJ, bytes(0x1000))
    uc.reg_write(R.UC_ARM64_REG_X19, OBJ)
    for off in (0x550, 0x554):
        uc.mem_write(OBJ + off, struct.pack("<f", 30.0))
    if break_line:
        uc.mem_write(OBJ + 0x148 + 6, b"\n")
    uc.emu_start(BASE + POPUP_FROM, BASE + POPUP_CALL)
    return regs_read(uc, R)


def choice_call(uc, R, row, highlighted, scroll):
    """the registers at the begin-text call of the dialogue choice loop for row `row` of a list that shows three rows, with
    the list scrolled by `scroll` (x19 = the list, x23 = the object + 0x550, x22 = the row, as the loop has them there)"""
    regs_zero(uc, R)
    for lo in (OBJ, PARTS, STRINGS):
        uc.mem_write(lo, bytes(0x1000))
    uc.reg_write(R.UC_ARM64_REG_X19, OBJ)
    uc.reg_write(R.UC_ARM64_REG_X23, OBJ + 0x550)
    uc.reg_write(R.UC_ARM64_REG_X22, row)
    uc.mem_write(OBJ + 0x80, struct.pack("<h", 3))
    uc.mem_write(OBJ + 0x6A, struct.pack("<h", scroll))
    for i in range(4):
        uc.mem_write(OBJ + 0x508 + 8 * i, struct.pack("<Q", PARTS + 0x100 * i))
        uc.mem_write(OBJ + 0x530 + 8 * i, struct.pack("<Q", STRINGS + 0x40 * i))
    if highlighted:
        uc.mem_write(OBJ + 0x550 + row, b"\x01")
    uc.emu_start(BASE + CHOICE_LOOP, BASE + CHOICE_CALL)
    return regs_read(uc, R)


def panel_call(uc, R, page, start, call):
    """the registers at one text call of a tutorial page routine: the routine's stack set-up runs first (it only stores
    constants), then the instructions from `start` up to the call, with a string in x0. The explaining text gets its colour
    register before the title's call, so that part runs for it too."""
    regs_zero(uc, R)
    uc.mem_write(STACK, bytes(0x10000))
    uc.emu_start(BASE + page, BASE + TUT_SETUP_END[page])
    if call == 0x5F98A8:
        uc.emu_start(BASE + 0x5F97F0, BASE + 0x5F9810)
    uc.reg_write(R.UC_ARM64_REG_X0, STRING)
    uc.emu_start(BASE + start, BASE + call)
    return regs_read(uc, R)


def imm16(word):
    """the 16-bit immediate of `movz w/x<reg>, #imm`, of the original `orr w<reg>, wzr, #1` of the option flag (1), else None"""
    if word & 0x7F800000 == 0x52800000:
        return (word >> 5) & 0xFFFF
    return 1 if word == 0x320003E3 else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--main", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "extract", "exefs_update", "main"))
    ap.add_argument("--ips", help="test the program as this IPS patch file leaves it (a built mod) instead of the built lists")
    a = ap.parse_args()
    try:
        from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UcError
        from unicorn import arm64_const as R
    except ImportError:
        raise SystemExit("unicorn is not installed in the virtual environment (pip install unicorn)")
    flat, _ = nso_tools.flat(open(a.main, "rb").read())
    size = (len(flat) + 0xFFF) & ~0xFFF

    def machine(words):
        """a machine with [(main+address, original word or None, new word)] applied"""
        uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        uc.mem_map(BASE, size)
        uc.mem_write(BASE, bytes(flat))
        for lo, hi in ((STACK, 0x10000), (OBJ, 0x1000), (STRING, 0x1000), (PARTS, 0x1000), (STRINGS, 0x1000)):  # whole pages
            uc.mem_map(lo, hi)
        uc.mem_map(0, 0x1000)  # the tutorial page routines' set-up reads pointers that are null here: they read as zero
        for addr, old, new in words:
            if old is not None:
                assert struct.unpack_from("<I", flat, addr)[0] == old, "main+0x%x does not hold %08x" % (addr, old)
            uc.mem_write(BASE + addr, struct.pack("<I", new))
        return uc

    orig = machine([])
    ours = DIALOGUE + QUESTION + OPTIONS + (stc.POPUP,) + (stc.CHOICES,) + stc.CHOICE_HIGHLIGHT + TUTORIAL
    if a.ips:
        ips = sus.ips_words(open(a.ips, "rb").read())
        entries = [(machine([(a_, dict(ours).get(a_), n) for a_, n in sorted(ips.items())]), os.path.basename(a.ips))]
    else:
        entries = [(machine([w[:3] for w in stc.colour_words(*b)[1]]), "dialogue %d, Yes/No %d, pop-up %d, choices %d, highlight %d, tutorial %d" % b) for b in BUILDS]

    def word(uc, addr):
        return struct.unpack("<I", uc.mem_read(BASE + addr, 4))[0]

    def changed(uc, addresses):
        """whether the machine holds other words than the program at all of these addresses or at none"""
        flags = [word(uc, a_) != o for a_, o in addresses]
        if any(flags) and not all(flags):
            raise SystemExit("the patch changes only part of the words of main+%s" % ", main+".join("%x" % addresses[i][0] for i, f in enumerate(flags) if not f))
        return all(flags)

    bad = 0
    for uc, name in entries:
        problems = []
        has_d, has_q, has_o = changed(uc, DIALOGUE), changed(uc, QUESTION), changed(uc, OPTIONS)
        has_popup, has_choices, has_hl = changed(uc, (stc.POPUP,)), changed(uc, (stc.CHOICES,)), changed(uc, stc.CHOICE_HIGHLIGHT)
        if has_q != has_o:
            problems.append("the patch recolours the options but not the question, or the other way round")
        flags = [imm16(word(uc, a_)) for a_, _ in stc.OPTION_FLAGS] if has_o else [1, 1]
        if None in flags:
            problems.append("an option's flag word is not a `movz`: %s" % ["%#x" % f if f is not None else "?" for f in flags])
            flags = [1 if f is None else f for f in flags]
        colour = imm16(word(uc, stc.YESNO_QUESTION[0])) if has_q else stc.YESNO_COLOUR
        popup = imm16(word(uc, stc.POPUP[0])) if has_popup else stc.POPUP_COLOUR
        choice = imm16(word(uc, stc.CHOICES[0])) if has_choices else stc.CHOICE_COLOUR
        highlight = [imm16(word(uc, a_)) for a_, _ in stc.CHOICE_HIGHLIGHT] if has_hl else [stc.CHOICE_TOP, stc.CHOICE_BOTTOM]
        if None in (popup, choice, highlight):
            problems.append("a colour word of the notice pop-up or of the dialogue choices is not a `movz`: %s" % [popup, choice, highlight])
        tutorial = [imm16(word(uc, a_)) for a_, _ in TUTORIAL] if changed(uc, TUTORIAL) else [stc.TUTORIAL_COLOUR] * 4
        if None in tutorial:
            problems.append("a colour word of the tutorial panel is not a `movz`: %s" % ["?" if t is None else "%#x" % t for t in tutorial])
            tutorial = [stc.TUTORIAL_COLOUR if t is None else t for t in tutorial]
        elif len(set(tutorial)) != 1:
            problems.append("the tutorial panel's four words load %s, not one index" % "/".join("%d" % t for t in tutorial))
        def emulate(call, *args):
            """`call(uc, …)`; a word that sends the code to an invalid address stops the emulator: reported, not fatal"""
            try:
                return call(uc, R, *args)
            except UcError as e:
                problems.append("the emulator stopped (%s) at main+%x, with %s: the patched code reads or writes where it may not" % (
                    e, uc.reg_read(R.UC_ARM64_REG_PC) - BASE, call.__name__))
                return None

        cases = 0

        def same(got, want, what):
            """counts a case; `got` must equal `want` register for register"""
            nonlocal cases
            cases += 1
            if got is None:
                return
            if got != want:
                problems.append("%s: the registers differ: w2 is %d, wanted %d, w4 is %s" % (what, got[2] & 0xFFFFFFFF, want[2] & 0xFFFFFFFF,
                                                                                              "%d" % (got[4] & 0xFFFFFFFF) if got[4] != want[4] else "right"))
        for f in (0, 1):
            for s in (0, 1):
                for p in POSITIONS:
                    same(emulate(option_call, f, s, *p), option_call(orig, R, f, s, *p), "another window (argument %d, selected %d, box %s)" % (f, s, p))
        for k, flag in enumerate(flags):
            for s in (0, 1):
                for p in POSITIONS:
                    got, want = emulate(option_call, flag, s, *p), option_call(orig, R, 1, s, *p)
                    want[2], want[21] = colour, flag  # the colour, and the argument itself (x21 keeps it)
                    same(got, want, "the Yes / No window, option %d (selected %d, box %s)" % (k + 1, s, p))
                    if got is not None and got[6] & 0xFF != 0xFF:
                        problems.append("the Yes / No window, option %d (selected %d, box %s): w6 is %#x, not full opacity" % (k + 1, s, p, got[6] & 0xFFFFFFFF))
        if has_o and flags != [stc.option_flag(colour)] * 2:
            problems.append("the Yes / No window passes %s for colour %d, not %#x for both options" % (
                "/".join("%#x" % f for f in flags), colour, stc.option_flag(colour)))
        was, now = label_stores(orig, R), label_stores(uc, R)
        d = imm16(word(uc, DIALOGUE[0][0]))
        want = (d, was[1], (was[2] & ~0xFFFF) | d, d) if has_d else was
        cases += 1
        if now != want:
            problems.append("the dialogue constructors make %s of the colour, not %s" % (now, want))
        for break_line in (False, True):
            got, want = emulate(popup_call, break_line), popup_call(orig, R, break_line)
            want[2] = popup
            same(got, want, "the notice pop-up (%s line break)" % ("with a" if break_line else "without a"))
        for scroll in (0, 1):
            for row in ROWS:
                for highlighted in (False, True):
                    got, want = emulate(choice_call, row, highlighted, scroll), choice_call(orig, R, row, highlighted, scroll)
                    want[24] = choice  # the loop keeps its colours in w24, w25 and w26
                    want[25], want[26] = highlight
                    if highlighted:
                        want[2], want[4] = highlight
                    else:
                        want[2] = choice
                    same(got, want, "the dialogue choices (row %d, %s, scrolled by %d)" % (row, "highlighted" if highlighted else "plain", scroll))
        for page, start, call, what, k in TUT_CALLS:
            got, want = emulate(panel_call, page, start, call), panel_call(orig, R, page, start, call)
            want[2] = tutorial[k]
            if k == 0:
                want[23] = tutorial[0]  # the first page keeps the colour of its title and of its explaining text in w23
            same(got, want, "the tutorial panel, %s" % what)
        print("%s: %d cases in the emulator, %s" % (name, cases, "%d mismatches" % len(problems) if problems else "0 mismatches"))
        for text in problems[:12]:
            print("   " + text)
        bad += len(problems)
    print("%d mismatches" % bad)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
