"""Scale the text that Fire Emblem: Three Houses (update 1.2.0) draws outside its dialogue: menus, the battle HUD, dialogue
choices, button hints, the small Yes / No boxes and the like. The dialogue keeps its own mod (tools/set_dialogue_font.py).

    py -I set_ui_scale.py PERCENT [--code PERCENT] [--frames] [--no-code] [--eden-dir DIR] [--build-only] [--quiet] [--show LO:HI]
    example:  set-ui-scale.cmd 18.75            18.75 % for everything
              set-ui-scale.cmd 18.75 --code 6.25   layout text 18.75 %, the text the program sizes itself 6.25 %
              set-ui-scale.cmd 0                 removes the mod

The game sizes its text in two ways, and both are scaled here:
  * Text panes of layout files (most menus, the battle HUD): every text window made from a layout pane gets its font size in
    one place, the text pane initialisation main+0x7f6090, which copies the pane's font size into the window
    (main+0x7f6910..main+0x7f6918). Three instructions there now multiply it by the factor first. Everything that reads a
    window's font size afterwards follows: the text cell (2 x font), the line advance, the height of a text block, wrapped
    paragraphs. Step: PERCENT. With --no-code this is the only part.
  * Text that the program sizes itself (the routine main+0x5c5e40 alone has 747 callers that pass a font size, mostly 26, 28
    or 30 px; the Yes / No boxes of the dialogue are drawn that way): all of it goes through the generic text size routine
    main+0x389a10, whose scale factor is the constant 1.0 (main+0x389a5c and main+0x389a6c). Those two instructions now hold
    the factor. Step: --code PERCENT, or PERCENT. Boxes with lines that fill them (the notice on the title screen) are
    overrun at 18.75 % (by up to 52 px) and at 12.5 % (by about 12 px); at 6.25 % that notice still fits.
Boxes, columns and positions stay where they are, so where the layout has no room the bigger text will overflow or be cut off
(the framed text of main+0x5c5e40 shrinks long labels to fit their frame instead).

The factors must be values the instruction can hold, so percentages come in steps of 6.25: 6.25, 12.5, 18.75, 25, 31.25, ...
Layout text panes flagged "scaled" in the layout (bit 4 of the pane's byte +0x5f; none seen in the game's layouts) keep the
game's own path and their size. The game builds its windows when a screen opens, so it has to be started again after a change.
With --frames two floats of the module's data (main+0xcb7e54, main+0xcb7e58: 767 and 267 px, the size of the windows of one
pop-up family at main+0x661000) grow with the text. That did not change the notice on the title screen, so it is off.

The dialogue is sized through the same generic routine, so the second part scales it too. tools/set_dialogue_font.py knows the
factor of the installed UI scale mod and builds the dialogue size that keeps its percentage (52 without the scale, 44 with
x1.1875, 49 with x1.0625, all for +30 %); after changing or removing the scale, run set-dialogue-font.cmd with the dialogue's
percentage again. tools/set_bigger_text.py (set-bigger-text.cmd) builds the two as one combined mod, and while that is
installed this tool steps aside.

The mod is built with tools/make_patch.py in dist/<name>/ and installed into Eden next to any other mod (it only replaces
other UI-scale mods made by this script). Only the IPS file is installed: the patch is applied by itself."""
import argparse
import os
import shutil
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TITLE_ID = "010055D009F78000"
PREFIX = "FE3H-ui-text-scale"
DIALOGUE_PREFIX = "FE3H-dialogue-font"
MERGED_PREFIX = "FE3H-bigger-text"  # the combined mod of tools/set_bigger_text.py, which holds both parts
STEP = 6.25  # percent per step (the factor is 1 + step/16)

# (address, original word) of the layout part, in the text pane initialisation main+0x7f6090. Before these the code has loaded
# the pane's font size into s8 and tested the "scaled" flag (bit 4 of pane+0x5f); a set flag branches over them.
LAYOUT_ORIGINAL = ((0x7F6910, 0xBD00FAE8), (0x7F6914, 0xB9407768), (0x7F6918, 0xB900FEE8))
FMUL_S8_S8_S9 = 0x1E290908       # fmul s8, s8, s9
STP_S8_S8_X23_F8 = 0x2D1F22E8    # stp s8, s8, [x23, #0xf8]
# (address, original word) of the code part, in the generic text size routine main+0x389a10: the two places that make its
# scale factor 1.0 (main+0x389a6c without resolution scaling, which almost every caller uses; main+0x389a5c otherwise, when
# the screen is not in the 720p mode, where the factor stays 2/3).
CODE_ORIGINAL = ((0x389A5C, 0x1E2E1001), (0x389A6C, 0x1E2E1000))
CODE_FACTOR_WORD = CODE_ORIGINAL[1][0]  # the word installed_factor() reads
DIALOGUE_SIZE_WORD = 0x478A30            # the label size instruction of the dialogue mod (mov w8, #N)
# (address, original word) of the optional frame part: 767.0 and 267.0, the size of the windows of the pop-up family at
# main+0x661000 (main+0x661d50 returns the first, main+0x6635b0 the second, each with 52 px per extra line); only that family
# reads them.
FRAME_ORIGINAL = ((0xCB7E54, 0x443FC000), (0xCB7E58, 0x43858000))  # 767.0, 267.0
FRAME_VALUES = (767.0, 267.0)


def factor(percent):
    """(n, k, effective percent): n = steps of STEP, k = 1 + n/16, or None when percent is not a positive step."""
    n = int(round(percent / STEP))
    return (n, 1.0 + n / 16.0, n * STEP) if n >= 1 else None


def is_step(f, percent):
    return f is not None and abs(f[2] - percent) < 1e-6


def fmov_imm8(k):
    """the 8-bit immediate of `fmov s, #k` for 1 <= k < 2 in steps of 1/16"""
    n = int(round((k - 1.0) * 16))
    if abs(1.0 + n / 16.0 - k) > 1e-9 or not 0 <= n <= 16:
        raise SystemExit("factor %g is not a multiple of 1/16 between 1 and 2" % k)
    return 0x70 + n if n < 16 else 0x00


def fmov_word(rd, imm8):
    return 0x1E201000 | (imm8 << 13) | rd


def imm8_value(imm8):
    """the value of an `fmov` immediate between 1 and 2 (imm8 0x70..0x7f, or 0x00 for 2.0), else None"""
    return 1.0 + (imm8 - 0x70) / 16.0 if 0x70 <= imm8 <= 0x7F else (2.0 if imm8 == 0 else None)


def fbits(v):
    """the 32-bit word of a float"""
    return struct.unpack("<I", struct.pack("<f", v))[0]


f32 = lambda v: struct.unpack("<f", struct.pack("<f", v))[0]  # a value rounded to single precision


def _check_encodings(fmov):
    try:
        import capstone
        md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
        dis = lambda w: next(md.disasm(w.to_bytes(4, "little"), 0))
        y, y1, y2 = dis(fmov), dis(FMUL_S8_S8_S9), dis(STP_S8_S8_X23_F8)
        if (y.mnemonic, y.op_str.split(",")[0], float(y.op_str.split("#")[1])) != ("fmov", "s9", imm8_value((fmov >> 13) & 0xFF)) \
                or (y1.mnemonic, y1.op_str) != ("fmul", "s8, s8, s9") or (y2.mnemonic, y2.op_str) != ("stp", "s8, s8, [x23, #0xf8]"):
            raise SystemExit("instruction encoding check failed: %s %s; %s %s; %s %s" % (
                y.mnemonic, y.op_str, y1.mnemonic, y1.op_str, y2.mnemonic, y2.op_str))
    except ImportError:
        pass


def scale_words(percent, layout=True, code=True, frames=False, code_percent=None):
    """[(address, original word, new word)] of the scale patch: layout text by the factor of `percent`, program-sized text by
    the factor of `code_percent` (default: the same), both multiples of STEP; with frames, the pop-up family's window size."""
    f, fc = factor(percent), factor(code_percent if code_percent is not None else percent)
    if not is_step(f, percent):
        raise SystemExit("%g is not a multiple of %g (the steps the instruction can hold)" % (percent, STEP))
    if not is_step(fc, code_percent if code_percent is not None else percent):
        raise SystemExit("%g is not a multiple of %g (the steps the instruction can hold)" % (code_percent, STEP))
    fmov9 = fmov_word(9, fmov_imm8(f[1]))  # fmov s9, #k
    _check_encodings(fmov9)
    words = []
    if layout:
        words += [(LAYOUT_ORIGINAL[0][0], LAYOUT_ORIGINAL[0][1], fmov9), (LAYOUT_ORIGINAL[1][0], LAYOUT_ORIGINAL[1][1], FMUL_S8_S8_S9),
                  (LAYOUT_ORIGINAL[2][0], LAYOUT_ORIGINAL[2][1], STP_S8_S8_X23_F8)]
    if code:
        imm8 = fmov_imm8(fc[1])
        words += [(CODE_ORIGINAL[0][0], CODE_ORIGINAL[0][1], fmov_word(1, imm8)), (CODE_ORIGINAL[1][0], CODE_ORIGINAL[1][1], fmov_word(0, imm8))]
    if frames:
        for (addr, old), v in zip(FRAME_ORIGINAL, FRAME_VALUES):
            if fbits(v) != old:
                raise SystemExit("main+%x should hold %g as %08x" % (addr, v, old))
            words.append((addr, old, fbits(f32(fc[1]) * f32(v))))
    return words


def scale_descriptions(percent, layout=True, code=True, frames=False, code_percent=None):
    """what the words of scale_words(percent, …) do, in their order"""
    f, fc = factor(percent), factor(code_percent if code_percent is not None else percent)
    out = []
    if layout and f:
        out += ["text pane initialisation main+0x7f6090, layout font size x%g: load the factor" % f[1],
                "text pane initialisation main+0x7f6090: multiply the pane's font size by it",
                "text pane initialisation main+0x7f6090: store it as the window's font size"]
    if code and fc:
        out += ["generic text size routine main+0x389a10, scale factor %g instead of 1.0 (resolution-scaled text outside the 720p mode)" % fc[1],
                "generic text size routine main+0x389a10, scale factor %g instead of 1.0 (all other callers: program-sized text)" % fc[1]]
    if frames and fc:
        out += ["pop-up family at main+0x661000, window size %g px instead of 767" % (767.0 * fc[1]),
                "pop-up family at main+0x661000, window size %g px instead of 267" % (267.0 * fc[1])]
    return out


def ips_words(ips):
    """{main+address: word} of the 4-byte records of IPS data (IPS offsets count from the NSO header: main + 0x100)."""
    out, p = {}, 5
    while p + 5 <= len(ips) and ips[p:p + 3] != b"EOF":
        off, n = int.from_bytes(ips[p:p + 3], "big"), int.from_bytes(ips[p + 3:p + 5], "big")
        if n == 4:
            out[off - 0x100] = int.from_bytes(ips[p + 5:p + 9], "little")
        p += 5 + n
    return out


def _mods(eden_dir, prefix):
    """[(folder name, {main+address: word} of the IPS in its exefs folder)] of the installed mods with this prefix"""
    load_dir = os.path.join(eden_dir, TITLE_ID)
    out = []
    for d in sorted(os.listdir(load_dir) if os.path.isdir(load_dir) else []):
        exefs = os.path.join(load_dir, d, "exefs")
        if d.startswith(prefix) and os.path.isdir(exefs):
            for f in sorted(os.listdir(exefs)):
                if f.lower().endswith(".ips"):
                    out.append((d, ips_words(open(os.path.join(exefs, f), "rb").read())))
    return out


def installed_factor(eden_dir):
    """the factor of the installed UI scale mod's part for program-sized text (1.0 when there is none or it has no such part);
    tools/set_bigger_text.py's combined mod counts too"""
    for d, words in _mods(eden_dir, PREFIX) + _mods(eden_dir, MERGED_PREFIX):
        w = words.get(CODE_FACTOR_WORD)
        if w is not None and (w & 0xFFE01FE0) == 0x1E201000:  # fmov (scalar, immediate), single precision: fmov_word(0, imm8)
            k = imm8_value((w >> 13) & 0xFF)
            if k:
                return k
    return 1.0


def installed_dialogue_size(eden_dir):
    """the label font size N (40 is the original) of the first installed dialogue mod or combined mod, or None"""
    for d, words in _mods(eden_dir, DIALOGUE_PREFIX) + _mods(eden_dir, MERGED_PREFIX):
        w = words.get(DIALOGUE_SIZE_WORD)
        if w is not None and (w & 0xFFE00000) == 0x52800000:  # movz w, #imm
            return (w >> 5) & 0xFFFF
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("percent", nargs="?", type=float, help="the step for layout text, in percent; 0 removes the mod")
    ap.add_argument("--code", type=float, help="another step for the text that the program sizes itself (default: the same)")
    ap.add_argument("--no-code", action="store_true", help="leave the text that the program sizes itself alone (and so the dialogue)")
    ap.add_argument("--frames", action="store_true", help="also grow the windows of one pop-up family (did not change the title screen's notice)")
    ap.add_argument("--layout-only", action="store_true", help="the same as --no-code")
    ap.add_argument("--eden-dir", default=os.path.join(os.environ.get("APPDATA", ""), "eden", "load"), help="the emulator's mod folder")
    ap.add_argument("--build-only", action="store_true", help="only write dist/<name>, do not touch the emulator's folders")
    ap.add_argument("--quiet", action="store_true", help="do not list every edited instruction")
    ap.add_argument("--show", help="passed to make_patch.py: print the patched disassembly of main+LO..main+HI")
    a = ap.parse_args()
    if a.percent is None:
        ap.error("give a percentage (steps of %g) or 0" % STEP)
    if not 0 <= a.percent <= 100 or (a.code is not None and not 0 < a.code <= 100):
        raise SystemExit("give percentages from 0 to 100")
    if a.layout_only:
        a.no_code = True
    code_pct = a.code if a.code is not None else a.percent
    before = installed_factor(a.eden_dir) if not a.build_only else 1.0
    dialogue = installed_dialogue_size(a.eden_dir) if not a.build_only else None
    load_dir = os.path.join(a.eden_dir, TITLE_ID)
    combined = [d for d in (os.listdir(load_dir) if os.path.isdir(load_dir) else []) if d.startswith(MERGED_PREFIX)]
    if combined and not a.build_only:
        raise SystemExit("The combined mod %s is installed, and it holds the UI scale together with the dialogue. Change or remove it with "
                         "set-bigger-text.cmd (0 removes it)." % ", ".join(combined))
    # what is installed now
    installed = [d for d in (os.listdir(load_dir) if os.path.isdir(load_dir) else []) if d.startswith(PREFIX)]

    def dialogue_note(after):
        """what to do about the dialogue mod when the factor that scales it changes"""
        if before == after or dialogue is None:
            return
        pct = (dialogue * before / 40.0 - 1.0) * 100.0
        print("The dialogue is sized by the same routine and is now drawn %s: run  set-dialogue-font.cmd %g  to keep its size (it was size %d)." % (
            "bigger" if after > before else "smaller", pct, dialogue))

    if a.percent == 0:
        if not a.build_only:
            for d in installed:
                shutil.rmtree(os.path.join(load_dir, d))
        print(("Would remove " if a.build_only else "Removed ") + (", ".join(installed) or "nothing")
              + " (the game draws its text at its original size again).")
        dialogue_note(1.0)
        return
    f, fc = factor(a.percent), factor(code_pct)
    if not is_step(f, a.percent) or not is_step(fc, code_pct):
        raise SystemExit("%s is not a step: give a multiple of %g (6.25, 12.5, 18.75, 25, 31.25, ...)" % (
            a.percent if not is_step(f, a.percent) else code_pct, STEP))
    k, kc, pct = f[1], fc[1], f[2]
    name = "%s-%spct" % (PREFIX, "%g" % pct)
    if a.code is not None:
        name += "-code%spct" % "%g" % fc[2]
    out = os.path.join(ROOT, "dist", name)
    words = scale_words(pct, code=not a.no_code, frames=a.frames, code_percent=None if a.no_code else code_pct)
    edits = ["main+0x%x:%08x:%08x:%s" % (addr, new, old, w) for (addr, old, new), w in zip(
        words, scale_descriptions(pct, code=not a.no_code, frames=a.frames, code_percent=None if a.no_code else code_pct))]
    title = "UI text +%g percent (x%g)" % (pct, k) if a.no_code or a.code is None else "UI text +%g pct, program-sized text +%g pct" % (pct, fc[2])
    cmd = [sys.executable, "-I", os.path.join(HERE, "make_patch.py"), "--main", os.path.join(ROOT, "extract", "exefs_update", "main"),
           "--out", out, "--title", title, "--force"] + edits
    if a.show:
        cmd += ["--show", a.show]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL if a.quiet else None)
    if a.no_code:
        print("UI text scale x%g (+%g %%) for layout text only." % (k, pct))
    elif a.code is None:
        print("UI text scale x%g (+%g %%): text is drawn with cells of %g x its original size." % (k, pct, k))
    else:
        print("UI text scale: layout text x%g (+%g %%), program-sized text (Yes / No boxes, labels, the dialogue) x%g (+%g %%)." % (k, pct, kc, fc[2]))
    print("Boxes, columns and positions stay where they are, so some text will overflow or be cut off.")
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
    shutil.copytree(os.path.join(out, "mod", "exefs"), os.path.join(dst, "exefs"))
    print("Installed in Eden: %s" % dst)
    if not a.no_code:
        dialogue_note(kc)
    print("Start the game again to see it.")


if __name__ == "__main__":
    main()
