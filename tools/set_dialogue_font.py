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

With the UI scale mod of tools/set_ui_scale.py installed (its part for program-sized text scales the dialogue too), a
percentage gives the size that keeps that percentage: 52 without the scale, 44 with x1.1875, both +30 %."""
import argparse
import os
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


def dialogue_words(size, ui_scale=1.0, pitch=True):
    """[(address, original word, new word, what it does)] of the dialogue mod for a label font size, under the factor of
    the UI scale mod's part for program-sized text (1.0 without it): the two size instructions and, when the dialogue is drawn
    bigger than the original, the line pitch fix (aiming at 54 / factor px before the factor)."""
    words = [(a_, size_word(r, ORIGINAL), size_word(r, size), what % (ORIGINAL, size)) for a_, r, what in SIZE_WORDS]
    if size * ui_scale > ORIGINAL and pitch:
        fix = pitch_fix(PITCH / ui_scale)
        words += [(a_, o, n, "line pitch fix in the label-drawing routine main+0x5ee2e0, part %d of %d (extra line spacing min(12, %g - cell))"
                  % (k + 1, len(fix), PITCH / ui_scale)) for k, (a_, o, n) in enumerate(fix) if o != n]
    return words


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
    a = ap.parse_args()
    if a.size is None and a.percent is None:
        ap.error("give a percentage or --size")
    ui_scale = a.ui_scale if a.ui_scale is not None else set_ui_scale.installed_factor(a.eden_dir)  # the installed UI scale mod scales the dialogue too
    if not 1.0 <= ui_scale < 4.0:
        raise SystemExit("--ui-scale must be a factor of at least 1 (1.125 = +12.5 %, 1.1875 = +18.75 %)")
    size = a.size if a.size is not None else int(round(ORIGINAL * (1.0 + a.percent / 100.0) / ui_scale))
    if not ORIGINAL <= size <= 58:
        raise SystemExit("size %d is outside %d..58 (58 is about +45 %, the most that keeps three lines in the box)" % (size, ORIGINAL))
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
    name = "%s-size%d" % (PREFIX, size)
    out = os.path.join(ROOT, "dist", name)
    edits = ["main+0x%x:%08x:%08x:%s" % (addr, new, old, what) for addr, old, new, what in dialogue_words(size, ui_scale, pitch=not a.no_pitch_fix)]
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
