"""One mod that makes the text of Fire Emblem: Three Houses (update 1.2.0) bigger: the dialogue, the menus and the rest of
the interface, in a single patch file. It combines what tools/set_dialogue_font.py and tools/set_ui_scale.py build, so that one
folder holds everything and the dialogue's line spacing always fits the factor of the other text.

    py -I set_bigger_text.py [--dialogue 30] [--menus 18.75] [--labels 12.5] [--eden-dir DIR] [--build-only] [--quiet] [--show LO:HI]
    py -I set_bigger_text.py 0                removes the mod from Eden (and nothing else)

    --dialogue PERCENT   the dialogue: 30 = 30 % bigger than in the original game (42 px glyph cells become 54.3 px);
                         0 adds nothing to it (it still follows --labels, but then with the game's own line spacing)
    --menus PERCENT      text of layout files (most menus, the battle HUD), in steps of 6.25; 0 leaves it alone
    --labels PERCENT     text that the program sizes itself (Yes / No boxes, pop-ups, labels, hints), in steps of 6.25; 0 leaves it
                         alone. The dialogue is sized through the same routine, so its label size is chosen to give --dialogue
                         under this factor, and its line spacing is fixed to keep three lines inside the box.
The defaults give +30 % for the dialogue, +18.75 % for menus and +12.5 % for the other text: 34 changed instructions
(2 sizes and 27 spacing words for the dialogue, 3 words for layout text, 2 words for the other text).

Boxes, columns and positions stay where they are, so where the layout has no room the bigger text overflows or is cut off.
Single-line labels in frames drawn by the program shrink to fit; lines that fill a box (the notice on the title screen) can
run past its edge.

The mod is built with tools/make_patch.py in dist/<name>/ (an IPS patch, a cheat file with the same words and a README of
the edits), read back and compared word by word with the program, and installed into Eden in place of the dialogue mod,
the UI scale mod and earlier combined mods. Start the game again after a change.

    py -I test_pitch_fix.py --ips dist/<name>/mod/exefs/<BUILD ID>.ips    emulates the dialogue part of the built file
    py -I test_ui_scale.py  --ips dist/<name>/mod/exefs/<BUILD ID>.ips    emulates the other two parts of the built file"""
import argparse
import os
import shutil
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I leaves the script's folder out of the path
import make_patch  # noqa: E402
import nso_tools  # noqa: E402
import set_dialogue_font as sdf  # noqa: E402
import set_ui_scale as sus  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TITLE_ID = sus.TITLE_ID
PREFIX = sus.MERGED_PREFIX
MAIN = os.path.join(ROOT, "extract", "exefs_update", "main")
REPLACED = (PREFIX, sus.DIALOGUE_PREFIX, sus.PREFIX)  # the folders of the mods this one combines


def bigger_text_words(dialogue, menus, labels):
    """(name of the mod, [(address, original word, new word, what it does)] sorted by address, how many words each
    part has: {"dialogue", "layout text", "program-sized text"})"""
    k_labels = sus.factor(labels)[1] if labels else 1.0
    words, counts, parts = [], {}, []
    if dialogue:
        size = int(round(sdf.ORIGINAL * (1.0 + dialogue / 100.0) / k_labels))
        if not sdf.ORIGINAL <= size <= 58:
            raise SystemExit("the dialogue would need label size %d, outside %d..58" % (size, sdf.ORIGINAL))
        words += sdf.dialogue_words(size, k_labels)
        counts["dialogue"] = len(words)
        parts.append("dialogue%g" % dialogue)
    layout = sus.scale_words(menus, layout=True, code=False) if menus else []
    code = sus.scale_words(labels, layout=False, code=True) if labels else []
    counts["layout text"], counts["program-sized text"] = len(layout), len(code)
    described = ((sus.scale_descriptions(menus, layout=True, code=False) if menus else [])
                 + (sus.scale_descriptions(labels, layout=False, code=True) if labels else []))
    words += [(a, o, n, what) for (a, o, n), what in zip(layout + code, described)]
    if menus:
        parts.append("menus%g" % menus)
    if labels:
        parts.append("labels%g" % labels)
    if not words:
        raise SystemExit("nothing to change: all three percentages are 0")
    words.sort(key=lambda w: w[0])
    dup = sorted(set(a for a, _, _, _ in words if sum(1 for w in words if w[0] == a) > 1))
    if dup:
        raise SystemExit("the parts change the same instruction: %s" % ", ".join("main+%x" % a for a in dup))
    return "%s-%s" % (PREFIX, "-".join(parts)), words, counts


def check_ips(path, words, flat):
    """the built IPS against the list: every address once, the program holds the original word, the file the new one"""
    got = sus.ips_words(open(path, "rb").read())
    want = {a: (o, n) for a, o, n, _ in words}
    bad = []
    for a, (o, n) in sorted(want.items()):
        if struct.unpack_from("<I", flat, a)[0] != o:
            bad.append("main+%x: the program does not hold the expected original word" % a)
        if got.get(a) != n:
            bad.append("main+%x: the patch file holds %s, expected %08x" % (a, "%08x" % got[a] if a in got else "nothing", n))
    for a in sorted(set(got) - set(want)):
        bad.append("main+%x: the patch file changes an instruction that is not in the list" % a)
    if bad:
        raise SystemExit("the built patch file is not as intended:\n  " + "\n  ".join(bad))
    return len(got)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("remove", nargs="?", type=float, help="0: remove the mod from Eden")
    ap.add_argument("--dialogue", type=float, default=30.0, help="the dialogue, in percent bigger than the original (default 30; 0 adds nothing to it, but it still follows --labels)")
    ap.add_argument("--menus", type=float, default=18.75, help="layout text, in steps of 6.25 (default 18.75; 0 leaves it alone)")
    ap.add_argument("--labels", type=float, default=12.5, help="program-sized text, in steps of 6.25 (default 12.5; 0 leaves it alone)")
    ap.add_argument("--eden-dir", default=os.path.join(os.environ.get("APPDATA", ""), "eden", "load"), help="the emulator's mod folder")
    ap.add_argument("--build-only", action="store_true", help="only write dist/<name>, do not touch the emulator's folders")
    ap.add_argument("--quiet", action="store_true", help="do not list every edited instruction")
    ap.add_argument("--show", help="passed to make_patch.py: print the patched disassembly of main+LO..main+HI")
    a = ap.parse_args()
    for v in (a.remove, a.dialogue, a.menus, a.labels):
        if v is not None and not 0 <= v <= 100:
            raise SystemExit("give percentages from 0 to 100")
    load_dir = os.path.join(a.eden_dir, TITLE_ID)
    folders = os.listdir(load_dir) if os.path.isdir(load_dir) else []
    installed = [d for d in folders if d.startswith(REPLACED)]
    if a.remove is not None:
        if a.remove != 0:
            raise SystemExit("the only positional argument is 0 (remove the mod); the percentages are options")
        if not a.build_only:
            for d in installed:
                shutil.rmtree(os.path.join(load_dir, d))
        print(("Would remove " if a.build_only else "Removed ") + (", ".join(installed) or "nothing")
              + " (the game draws its text as it does by itself again).")
        return
    for v, what in ((a.menus, "--menus"), (a.labels, "--labels")):
        if v and not sus.is_step(sus.factor(v), v):
            raise SystemExit("%s is not a step: give a multiple of %g (6.25, 12.5, 18.75, 25, 31.25, ...)" % (v, sus.STEP))
    k = sus.factor(a.labels)[1] if a.labels else 1.0
    name, words, counts = bigger_text_words(a.dialogue, a.menus, a.labels)
    out = os.path.join(ROOT, "dist", name)
    size = ((next(n for a_, _, n, _ in words if a_ == sus.DIALOGUE_SIZE_WORD) >> 5) & 0xFFFF) if a.dialogue else None
    title = "Bigger text: dialogue +%g%%, menus +%g%%, labels +%g%%" % (a.dialogue, a.menus, a.labels)
    edits = ["main+0x%x:%08x:%08x:%s" % (addr, new, old, what) for addr, old, new, what in words]
    cmd = [sys.executable, "-I", os.path.join(HERE, "make_patch.py"), "--main", MAIN, "--out", out, "--title", title, "--force"] + edits
    if a.show:
        cmd += ["--show", a.show]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL if a.quiet else None)
    flat, _ = nso_tools.flat(open(MAIN, "rb").read())
    count = check_ips(os.path.join(out, "mod", "exefs", make_patch.BUILD_ID.upper() + ".ips"), words, flat)
    print("%s: one mod with %d changed instructions (%d for the dialogue, %d for layout text, %d for program-sized text)." % (
        name, count, counts.get("dialogue", 0), counts["layout text"], counts["program-sized text"]))
    if size is not None:
        print("Dialogue: label size %d = %+.1f %% (cells of %.1f px instead of %.1f); line pitch 54 px, so three lines stay in the box." % (
            size, (size * sdf.LATIN_FACTOR * k / (sdf.ORIGINAL * sdf.LATIN_FACTOR) - 1.0) * 100.0, size * sdf.LATIN_FACTOR * k, sdf.ORIGINAL * sdf.LATIN_FACTOR))
    elif k != 1.0:
        print("Dialogue: no size of its own, but it is sized by the same routine as the other text, so it is drawn x%g with the game's own "
              "line spacing (a third line may then run under the border of the box; --dialogue adds the line pitch fix)." % k)
    print("Menus (layout text) x%g; other text (Yes / No boxes, pop-ups, labels) x%g." % (sus.factor(a.menus)[1] if a.menus else 1.0, k))
    print("Boxes and positions stay where they are, so where there is no room the bigger text overflows or is cut off.")
    if a.build_only:
        return
    if not os.path.isdir(load_dir):
        raise SystemExit("Eden's mod folder for the game was not found: %s (use --eden-dir)" % load_dir)
    for d in installed:
        shutil.rmtree(os.path.join(load_dir, d))
    shutil.copytree(os.path.join(out, "mod"), os.path.join(load_dir, name))
    print("Installed in Eden: %s" % os.path.join(load_dir, name))
    print("Start the game again to see it.")


if __name__ == "__main__":
    main()
