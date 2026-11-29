"""Change the colour of five texts of Fire Emblem: Three Houses (update 1.2.0): the dialogue, the Yes / No window of event
scenes (its question and its two options), the notice pop-up of event scenes (a parchment box with explaining text; the notice
on the title screen is one), the vertical list of dialogue choices and the tutorial panel of battles (the parchment sheet
with a title, a picture, an explaining text and a page counter). By default all of them become solid black.

The game gives every text a colour index, which the drawing code looks up in a table of 211 colours that the program builds
when it starts (main+0x3a2270 writes the table at *[main+0x1aa8938]; 32 bits per entry: alpha, red, green and blue from the
top). The dialogue uses entry 8 (95, 90, 72) and the other four entry 46 (77, 73, 58). This script builds the mod that
points them at other entries with tools/make_patch.py, puts it in dist/<name>/ and installs it into Eden as a mod of its own.

    py -I set_text_colour.py [--dialogue N] [--yesno N] [--popup N] [--choices N] [--choices-highlight N] [--tutorial N]
                              [--eden-dir DIR] [--build-only] [--quiet] [--show LO:HI]
    py -I set_text_colour.py 0                removes the mod from Eden (and nothing else)

--dialogue N            palette index of the dialogue text; 8 is the original, 0 leaves the dialogue alone
--yesno N               palette index of the question and of both options of the Yes / No window; 46 is the original, 0 leaves
                        the window alone. The index has to be 46 or more (see the options below).
--popup N               palette index of the text of the notice pop-up; 46 is the original, 0 leaves it alone
--choices N             palette index of the dialogue choices that are not highlighted; 46 is the original, 0 leaves them alone
--choices-highlight N   palette index of the highlighted dialogue choice, which the game draws as a gradient from yellow to
                        orange; 0 (the default) leaves it as it is, an index makes it one solid colour
--tutorial N            palette index of the texts of the tutorial panel: its title, its explaining text and its page counter,
                        in both kinds of page; 46 is the original, 0 leaves the panel alone
The default is 136 for all: black, (0, 0, 0). Other entries: 137 white, 0 and 10 near-black (35, 33, 33), 91 (26, 26, 26),
95 (64, 64, 64), 140 red, 139 blue, 175 the red of the Black Eagles, 177 the blue of the Blue Lions. Asking for a text's
original index changes nothing for it.

The words:
  * Dialogue (2 words): the two constructors that build the event scene's text labels (main+0x4789d0, main+0x47aaf0) store the
    colour index and the size 40 together into each label (main+0x478a24, main+0x47ab70). They now store the new index; the
    size is not touched (the bigger-text mods change it at main+0x478a30 and main+0x47ab98).
  * Yes / No question (1 word): the window's draw routine main+0x5eeba0 passes the index to the text call (main+0x5eede0).
  * Yes / No options (4 words): both options are drawn by a routine that six windows share (main+0x5c5950) and that holds the
    index 46 itself, so it cannot be changed for one window directly. Its fourth argument only counts for its low byte (full
    or half opacity) and every caller passes 0 or 1. Two words make the routine take the index as 46 + (argument >> 8) (a float
    addition of zero gives room for the first), and two words make the Yes / No window pass ((N - 46) << 8) | 1 (main+0x5eee60,
    main+0x5eee8c). The other five windows pass 0 or 1 and still get 46.
  * Notice pop-up (1 word): its draw routine main+0x5ee770 (the next class after the Yes / No window) passes the index to its
    text call (main+0x5ee960).
  * Dialogue choices (1 word): the draw loop main+0x47bad0 holds the colour of every choice that is not highlighted
    (main+0x47bc88) and the two colours of the highlighted one (main+0x47bc8c: yellow, main+0x47bc90: orange, the bottom of
    its gradient); the loop calls begin text at main+0x47bd3c.
  * Tutorial panel (4 words): the panel is the class with the vtable main+0x1a3a1a0; its draw routine main+0x5f9380 picks one
    of two page routines by the window's kind. The page with a title and an explaining text, main+0x5f93a0, loads the colour
    of both into w23 (main+0x5f9808) and passes it to its text calls main+0x5f9834 and main+0x5f98a8, and loads the colour
    of its page counter at main+0x5f99b0 (call main+0x5f99c8); the other page, main+0x5f99f0, does the same at main+0x5f9c8c
    and main+0x5f9d78. Both page routines belong to this class alone.

What stays: the glow that the game draws over the selected Yes / No option lies over its text, so that text keeps a tint of
it; the highlighted dialogue choice keeps its gradient unless --choices-highlight is given; the "B Close" hint in the corner
of the tutorial panel is the button hint the game shows everywhere else too and is not one of these words. Nothing else
changes: the boxes, every other colour and the palette itself stay as they are.

The mod sits next to the bigger-text mods in Eden (no common instruction) and can be switched off in the game's add-ons window.
The game reads the colours when it draws, so it has to be started again after a change.

    py -I test_text_colour.py --ips dist/<name>/mod/exefs/<BUILD ID>.ips    emulates the words of the built file"""
import argparse
import os
import shutil
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I leaves the script's folder out of the path
import make_patch  # noqa: E402
import nso_tools  # noqa: E402
import set_bigger_text as sbt  # noqa: E402
import set_ui_scale as sus  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TITLE_ID = sus.TITLE_ID
PREFIX = "FE3H-text-colour"
MAIN = os.path.join(ROOT, "extract", "exefs_update", "main")
BLACK = 136  # palette entry: (0, 0, 0)
DIALOGUE_COLOUR = 8  # the dialogue's original entry
YESNO_COLOUR = POPUP_COLOUR = CHOICE_COLOUR = TUTORIAL_COLOUR = 46  # the original entries of the other four
CHOICE_TOP, CHOICE_BOTTOM = 197, 198  # the highlighted dialogue choice: (255, 246, 149) shading down to (255, 140, 55)
PALETTE = 211  # entries the program builds (0..210)

# (address, register, original word, what it does) of the dialogue. Each constructor loads the index into the low half and
# 40 (a second copy of the size) into the high half of a 64-bit register and stores the pair: main+0x478a2c into +0x288 of
# the label window (main+0x4789d0), main+0x47abb0 and main+0x47ac9c into +0x6d8 and +0xf00 of the composite text window
# (main+0x47aaf0, its two labels). The original word is `orr x<reg>, xzr, #<bit 3>`, which can only hold a few indices;
# `movz x<reg>, #index` holds any.
DIALOGUE_WORDS = ((0x478A24, 8, 0xB21D03E8, "event-scene text window constructor main+0x4789d0: dialogue colour %d -> %d"),
                  (0x47AB70, 25, 0xB21D03F9, "composite text window constructor main+0x47aaf0: dialogue colour %d -> %d (both of its text labels)"))
# (address, original word) in the draw routine of the Yes / No window main+0x5eeba0: `mov w2, #46` before the question's text
# call main+0x5eede4, and `mov w3, #1` (the shared option routine's fourth argument) before its two calls main+0x5eee64 and
# main+0x5eee90.
YESNO_QUESTION = (0x5EEDE0, 0x528005C2)
OPTION_FLAGS = ((0x5EEE60, 0x320003E3), (0x5EEE8C, 0x320003E3))
# (address, original word) in the shared option routine main+0x5c5950, on the way to its text call main+0x5c5c5c: `fadd s1,
# s1, s8` adds the zero of s8 to a position (the free slot), and `mov w2, #46` is the colour the text gets. w21 still holds
# the fourth argument there.
OPTION_ROUTINE = ((0x5C5C3C, 0x1E282821), (0x5C5C4C, 0x528005C2))
LSR_W2_W21_8 = 0x53087EA2  # lsr w2, w21, #8
ADD_W2_W2_46 = 0x1100B842  # add w2, w2, #46
# (address, original word) of the notice pop-up: `mov w2, #46` in its draw routine main+0x5ee770, before the text call
# main+0x5ee984.
POPUP = (0x5EE960, 0x528005C2)
# (address, original word) in the dialogue choice loop main+0x47bad0, before its begin-text call main+0x47bd3c: `mov w24,
# #46` is the colour of every choice that is not highlighted; `mov w25, #197` and `mov w26, #198` are the colour and the
# bottom colour of the highlighted one.
CHOICES = (0x47BC88, 0x528005D8)
CHOICE_HIGHLIGHT = ((0x47BC8C, 0x528018B9), (0x47BC90, 0x528018DA))
# (address, register, original word, what it does) of the tutorial panel. The page routine main+0x5f93a0 loads the colour of
# its title and of its explaining text into w23 (main+0x5f9808) and passes it in w2 to main+0x5c5e40 (main+0x5f9834,
# main+0x5f98a8); its page counter gets w2 at main+0x5f99b0 (call main+0x5f99c8). The other page routine, main+0x5f99f0,
# does the same at main+0x5f9c8c (call main+0x5f9ca8) and main+0x5f9d78 (call main+0x5f9d88).
TUTORIAL = ((0x5F9808, 23, 0x528005D7, "tutorial panel, page routine main+0x5f93a0: colour of the title and of the explaining text %d -> %d"),
            (0x5F99B0, 2, 0x528005C2, "tutorial panel, page routine main+0x5f93a0: page counter colour %d -> %d"),
            (0x5F9C8C, 2, 0x528005C2, "tutorial panel, page routine main+0x5f99f0: text colour %d -> %d"),
            (0x5F9D78, 2, 0x528005C2, "tutorial panel, page routine main+0x5f99f0: page counter colour %d -> %d"))
# (a part's name, the short name the cheat's title uses, the addresses of its words), for counting the words and naming the
# black texts
PARTS = (("dialogue", "dialogue", tuple(a_ for a_, _, _, _ in DIALOGUE_WORDS)),
         ("Yes / No window", "Yes/No", (YESNO_QUESTION[0],) + tuple(a_ for a_, _ in OPTION_ROUTINE) + tuple(a_ for a_, _ in OPTION_FLAGS)),
         ("notice pop-up", "pop-up", (POPUP[0],)),
         ("dialogue choices", "choices", (CHOICES[0],) + tuple(a_ for a_, _ in CHOICE_HIGHLIGHT)),
         ("tutorial panel", "tutorial", tuple(a_ for a_, _, _, _ in TUTORIAL)))


def movz(reg, imm, x=False):
    """movz w<reg>, #imm (x<reg> with x=True); imm has 16 bits"""
    return (0xD2800000 if x else 0x52800000) | ((imm & 0xFFFF) << 5) | reg


def is_movz(word, imm):
    """whether `word` is `movz w/x<reg>, #imm`"""
    return word & 0x7F800000 == 0x52800000 and (word >> 5) & 0xFFFF == imm


def option_flag(colour):
    """the fourth argument the Yes / No window passes for an option of colour `colour`: the low byte is the original flag
    (1: fully opaque), the bits above say how far the colour is above 46"""
    return ((colour - YESNO_COLOUR) << 8) | 1


def _check_encoding(word, text):
    """the instruction word reads back as `text` (when capstone is installed)"""
    try:
        import capstone
    except ImportError:
        pass
    else:
        y = next(capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM).disasm(word.to_bytes(4, "little"), 0))
        if "%s %s" % (y.mnemonic, y.op_str) != text:
            raise SystemExit("instruction encoding check failed: %08x reads as %s %s, expected %s" % (word, y.mnemonic, y.op_str, text))


def _check_encodings():
    """the fixed words, and the `movz` forms with the black index"""
    for word, text in ((LSR_W2_W21_8, "lsr w2, w21, #8"), (ADD_W2_W2_46, "add w2, w2, #0x2e"), (movz(8, BLACK, x=True), "mov x8, #0x88"),
                       (movz(2, BLACK), "mov w2, #0x88"), (movz(3, option_flag(BLACK)), "mov w3, #0x5a01"), (movz(24, BLACK), "mov w24, #0x88"),
                       (movz(25, BLACK), "mov w25, #0x88"), (movz(26, BLACK), "mov w26, #0x88"), (movz(23, BLACK), "mov w23, #0x88")):
        _check_encoding(word, text)


def colour_words(dialogue, yesno, popup, choices, highlight, tutorial):
    """(name of the mod, [(address, original word, new word, what it does)] sorted by address). A text whose index is its
    original one is left out, so that asking for the game's own colour changes nothing."""
    for v, what, least in ((dialogue, "--dialogue", 0), (yesno, "--yesno", YESNO_COLOUR), (popup, "--popup", 0), (choices, "--choices", 0),
                           (highlight, "--choices-highlight", 0), (tutorial, "--tutorial", 0)):
        if v and not least <= v < PALETTE:
            raise SystemExit("%s must be between %d and %d (the palette has %d entries)%s" % (
                what, least, PALETTE - 1, PALETTE, "; the Yes / No options can only be moved to 46 or above" if least else ""))
    words = [(a_, o, movz(r, dialogue, x=True), what % (DIALOGUE_COLOUR, dialogue)) for a_, r, o, what in DIALOGUE_WORDS] if dialogue and dialogue != DIALOGUE_COLOUR else []
    if yesno and yesno != YESNO_COLOUR:
        words.append((YESNO_QUESTION[0], YESNO_QUESTION[1], movz(2, yesno), "Yes / No window draw routine main+0x5eeba0: question colour %d -> %d" % (YESNO_COLOUR, yesno)))
        words.append((OPTION_ROUTINE[0][0], OPTION_ROUTINE[0][1], LSR_W2_W21_8, "option routine main+0x5c5950 (in place of a float addition of zero): the bits above the low byte of its fourth argument"))
        words.append((OPTION_ROUTINE[1][0], OPTION_ROUTINE[1][1], ADD_W2_W2_46, "option routine main+0x5c5950: option colour 46 -> 46 plus those bits"))
        words += [(a_, o, movz(3, option_flag(yesno)), "Yes / No window draw routine main+0x5eeba0: option %d asks for colour %d" % (k + 1, yesno))
                  for k, (a_, o) in enumerate(OPTION_FLAGS)]
    if popup and popup != POPUP_COLOUR:
        words.append((POPUP[0], POPUP[1], movz(2, popup), "notice pop-up draw routine main+0x5ee770: text colour %d -> %d" % (POPUP_COLOUR, popup)))
    if choices and choices != CHOICE_COLOUR:
        words.append((CHOICES[0], CHOICES[1], movz(24, choices), "dialogue choice loop main+0x47bad0: colour of the choices that are not highlighted %d -> %d" % (CHOICE_COLOUR, choices)))
    if highlight:
        words.append((CHOICE_HIGHLIGHT[0][0], CHOICE_HIGHLIGHT[0][1], movz(25, highlight), "dialogue choice loop main+0x47bad0: highlighted choice, top colour %d -> %d" % (CHOICE_TOP, highlight)))
        words.append((CHOICE_HIGHLIGHT[1][0], CHOICE_HIGHLIGHT[1][1], movz(26, highlight), "dialogue choice loop main+0x47bad0: highlighted choice, bottom colour %d -> %d (one solid colour)" % (CHOICE_BOTTOM, highlight)))
    if tutorial and tutorial != TUTORIAL_COLOUR:
        words += [(a_, o, movz(r, tutorial), what % (TUTORIAL_COLOUR, tutorial)) for a_, r, o, what in TUTORIAL]
    if not words:
        raise SystemExit("nothing to change: every index is the game's own; 0 also leaves a text alone")
    words.sort(key=lambda w: w[0])
    _check_encodings()
    parts = ["dialogue%d" % (dialogue or DIALOGUE_COLOUR), "yesno%d" % (yesno or YESNO_COLOUR), "popup%d" % (popup or POPUP_COLOUR),
             "choices%d" % (choices or CHOICE_COLOUR)] + (["highlight%d" % highlight] if highlight else []) + ["tutorial%d" % (tutorial or TUTORIAL_COLOUR)]
    return "%s-%s" % (PREFIX, "-".join(parts)), words


def cheat_title(words):
    """the cheat's title (under 64 characters): the texts that are black, when that fits; else a pointer to the README.
    The Yes / No options carry their colour in the flag ((N - 46) << 8) | 1, and the routine's two words are not colours."""
    new = dict((a_, n) for a_, _, n, _ in words)
    black = []
    for _, short, addresses in PARTS:
        if addresses[0] not in new:
            continue
        if addresses[0] == YESNO_QUESTION[0]:
            yes = is_movz(new[YESNO_QUESTION[0]], BLACK) and all(new.get(a_) == movz(3, option_flag(BLACK)) for a_, _ in OPTION_FLAGS)
        else:
            yes = all(is_movz(new[a_], BLACK) for a_ in addresses if a_ in new)
        if yes:
            black.append(short)
    title = "Black text: " + ", ".join(black)
    return title if black and len(title) < 64 else "Text colour mod (see README)"


def other_mods(load_dir, words):
    """installed mods (other than this tool's) whose patch file changes one of the instructions in `words`"""
    hit = []
    for d in (os.listdir(load_dir) if os.path.isdir(load_dir) else []):
        exefs = os.path.join(load_dir, d, "exefs")
        if d.startswith(PREFIX) or not os.path.isdir(exefs):
            continue
        for f in sorted(os.listdir(exefs)):
            if f.lower().endswith(".ips"):
                got = sus.ips_words(open(os.path.join(exefs, f), "rb").read())
                same = sorted(a_ for a_, _, n, _ in words if a_ in got)
                if same:
                    hit.append("%s (main+%s)" % (d, ", main+".join("%x" % a_ for a_ in same)))
    return hit


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("remove", nargs="?", type=float, help="0: remove the mod from Eden")
    ap.add_argument("--dialogue", type=int, default=BLACK, help="palette index of the dialogue text (default 136, black; 8 is the original; 0 leaves it alone)")
    ap.add_argument("--yesno", type=int, default=BLACK, help="palette index of the question and the options of the Yes / No window (default 136, black; 46 is the original; 0 leaves them alone)")
    ap.add_argument("--popup", type=int, default=BLACK, help="palette index of the text of the notice pop-up (default 136, black; 46 is the original; 0 leaves it alone)")
    ap.add_argument("--choices", type=int, default=BLACK, help="palette index of the dialogue choices that are not highlighted (default 136, black; 46 is the original; 0 leaves them alone)")
    ap.add_argument("--choices-highlight", type=int, default=0, help="palette index of the highlighted dialogue choice (default 0: the game's yellow-to-orange gradient stays)")
    ap.add_argument("--tutorial", type=int, default=BLACK, help="palette index of the texts of the tutorial panel (default 136, black; 46 is the original; 0 leaves it alone)")
    ap.add_argument("--eden-dir", default=os.path.join(os.environ.get("APPDATA", ""), "eden", "load"), help="the emulator's mod folder")
    ap.add_argument("--build-only", action="store_true", help="only write dist/<name>, do not touch the emulator's folders")
    ap.add_argument("--quiet", action="store_true", help="do not list every edited instruction")
    ap.add_argument("--show", help="passed to make_patch.py: print the patched disassembly of main+LO..main+HI")
    a = ap.parse_args()
    load_dir = os.path.join(a.eden_dir, TITLE_ID)
    installed = [d for d in (os.listdir(load_dir) if os.path.isdir(load_dir) else []) if d.startswith(PREFIX)]
    if a.remove is not None:
        if a.remove != 0:
            raise SystemExit("the only positional argument is 0 (remove the mod); the colours are options")
        if not a.build_only:
            for d in installed:
                shutil.rmtree(os.path.join(load_dir, d))
        print(("Would remove " if a.build_only else "Removed ") + (", ".join(installed) or "nothing") + " (the game draws its text in its own colours again).")
        return
    name, words = colour_words(a.dialogue, a.yesno, a.popup, a.choices, a.choices_highlight, a.tutorial)
    out = os.path.join(ROOT, "dist", name)
    edits = ["main+0x%x:%08x:%08x:%s" % (addr, new, old, what) for addr, old, new, what in words]
    title = cheat_title(words)
    cmd = [sys.executable, "-I", os.path.join(HERE, "make_patch.py"), "--main", MAIN, "--out", out, "--title", title, "--force"] + edits
    if a.show:
        cmd += ["--show", a.show]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL if a.quiet else None)
    flat, _ = nso_tools.flat(open(MAIN, "rb").read())
    count = sbt.check_ips(os.path.join(out, "mod", "exefs", make_patch.BUILD_ID.upper() + ".ips"), words, flat)
    changed_ = [a_ for a_, _, _, _ in words]
    per_part = ["%d for the %s" % (sum(1 for a_ in addresses if a_ in changed_), part) for part, _, addresses in PARTS if any(a_ in changed_ for a_ in addresses)]
    print("%s: %d changed instructions (%s)." % (name, count, ", ".join(per_part)))
    print("Palette index: %s (the game's own are 8 for the dialogue and 46 for the others)." % ", ".join(
        "%s for the %s" % (v or "unchanged", part) for v, (part, _, _) in zip((a.dialogue, a.yesno, a.popup, a.choices, a.tutorial), PARTS)))
    print("The glow over the selected Yes / No option is drawn over its text, so that text keeps a tint of it; the highlighted dialogue choice keeps its%s gradient." % (
        " new colour instead of" if a.choices_highlight else " yellow-to-orange"))
    if a.build_only:
        return
    if not os.path.isdir(load_dir):
        raise SystemExit("Eden's mod folder for the game was not found: %s (use --eden-dir)" % load_dir)
    clash = other_mods(load_dir, words)
    if clash:
        raise SystemExit("another installed mod changes instructions this mod changes too: %s (the patch applied last wins)" % "; ".join(clash))
    for d in installed:
        if d != name:
            shutil.rmtree(os.path.join(load_dir, d))
    shutil.copytree(os.path.join(out, "mod"), os.path.join(load_dir, name))
    print("Installed in Eden: %s" % os.path.join(load_dir, name))
    print("It sits next to the bigger-text mod; start the game again to see it.")


if __name__ == "__main__":
    main()
