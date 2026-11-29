"""One mod for the text of Fire Emblem: Three Houses (update 1.2.0): bigger text everywhere, the dialogue's text started
further left and five texts solid black, in a single patch file. It combines what tools/set_dialogue_font.py,
tools/set_ui_scale.py and tools/set_text_colour.py build, so that one folder holds everything and the dialogue's line
spacing always fits the factor of the other text. Every part can be changed or switched off.

    py -I set_bigger_text.py [--dialogue 30] [--shift 60] [--menus 18.75] [--labels 12.5] [--no-colour | --colour-... N]
                             [--name NAME] [--eden-dir DIR] [--build-only] [--quiet] [--show LO:HI]
    py -I set_bigger_text.py 0                removes the mod from Eden (and nothing else)

    --dialogue PERCENT   the dialogue: 30 = 30 % bigger than in the original game (42 px glyph cells become 54.3 px);
                         0 adds nothing to it (it still follows --labels, but then with the game's own line spacing)
    --shift PX           start the dialogue's text PX further left, in the room the game leaves between the box's left
                         ornament and the text (about 135 px in 1080p), so that long lines reach the portrait later. It is
                         the dialogue alone (labels with a font size above 40), through the line pitch fix, and it counts the
                         pixels of the screen the game draws: 1080p docked, 720p handheld, where it is half again as much.
                         0 leaves the text where the game starts it.
    --menus PERCENT      text of layout files (most menus, the battle HUD), in steps of 6.25; 0 leaves it alone
    --labels PERCENT     text that the program sizes itself (Yes / No boxes, pop-ups, labels, hints), in steps of 6.25; 0 leaves it
                         alone. The dialogue is sized through the same routine, so its label size is chosen to give --dialogue
                         under this factor, and its line spacing is fixed to keep three lines inside the box.
    --no-colour          leave every text in the game's colours
    --colour-dialogue N, --colour-yesno N, --colour-popup N, --colour-choices N, --colour-highlight N, --colour-tutorial N
                         the palette index of one text: the dialogue; the question and the options of the Yes / No window; the
                         notice pop-up; the dialogue choices that are not highlighted; the highlighted dialogue choice, which the
                         game draws as a gradient; the tutorial panel. The default is 136, black, for all but the highlighted
                         choice, which keeps its gradient. 0 leaves a text alone. tools/set_text_colour.py says what each text
                         is, and tools/text_palette.py lists the entries.
The defaults give the dialogue +30 % and 60 px further left, +18.75 % for menus, +12.5 % for the other text, and black for the
dialogue, the Yes / No window, the notice pop-up, the dialogue choices and the tutorial panel: 49 changed instructions
(31 for the dialogue, 3 for layout text, 2 for program-sized text, 13 for the colours).

Boxes, columns and positions stay where they are (only the dialogue's text starts further left), so where the layout has no
room the bigger text overflows or is cut off. Single-line labels in frames drawn by the program shrink to fit; lines that
fill a box (the notice on the title screen) can run past its edge. What stays of the game's colours: the tint the glow leaves
on the selected Yes / No option and the gradient of the highlighted dialogue choice.

The mod is built with tools/make_patch.py in dist/<name>/ (an IPS patch, a cheat file with the same words and a README of
the edits), read back and compared word by word with the program, and installed into Eden in place of every earlier mod of
this project: the dialogue mod, the UI scale mod, earlier combined mods and the text colour mod. Start the game again after
a change.

The mod's folder is named after its parts (FE3H-bigger-text-dialogue30-shift60-menus18.75-labels12.5-black), so that builds
made for testing tell apart what is in them. Eden and Peanuts show a mod under its folder's name. --name gives the folder a
name of its own, as a release has (FE3H-bigger-text-v1.0.2); it has to start with FE3H-bigger-text, so that installing still
replaces this project's earlier mods.

    py -I test_pitch_fix.py --ips dist/<name>/mod/exefs/<BUILD ID>.ips       emulates the line pitch fix of the built file
    py -I test_ui_scale.py  --ips dist/<name>/mod/exefs/<BUILD ID>.ips       the other two size parts of the built file
    py -I test_dialogue_shift.py --ips dist/<name>/mod/exefs/<BUILD ID>.ips   the shifted dialogue text of the built file
    py -I test_text_colour.py --ips dist/<name>/mod/exefs/<BUILD ID>.ips     the colours of the built file"""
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
COLOUR_PREFIX = "FE3H-text-colour"  # tools/set_text_colour.py's own mod, which this one takes in
REPLACED = (PREFIX, sus.DIALOGUE_PREFIX, sus.PREFIX, COLOUR_PREFIX)  # the folders of the mods this one combines
DEFAULT_SHIFT = 60.0
# (dialogue, Yes / No window, notice pop-up, dialogue choices, highlighted choice, tutorial panel): black, and the game's
# gradient for the highlighted choice
DEFAULT_COLOURS = (136, 136, 136, 136, 0, 136)
COLOUR_OPTIONS = {  # --colour-<name>: the text it colours, and the help that goes with it
    "dialogue": "palette index of the dialogue (default 136, black; 8 is the game's own; 0 leaves it alone)",
    "yesno": "palette index of the question and of the options of the Yes / No window (default 136, black; 46 is the game's own; 0 leaves them alone)",
    "popup": "palette index of the notice pop-up's text (default 136, black; 46 is the game's own; 0 leaves it alone)",
    "choices": "palette index of the dialogue choices that are not highlighted (default 136, black; 46 is the game's own; 0 leaves them alone)",
    "highlight": "palette index of the highlighted dialogue choice (default 0: the game's yellow-to-orange gradient stays; an index makes it one solid colour)",
    "tutorial": "palette index of the tutorial panel's texts (default 136, black; 46 is the game's own; 0 leaves it alone)",
}


def colour_part(colours):
    """(how the colour part is named in the mod's name, its words) for six palette indices (dialogue, Yes / No window, notice
    pop-up, dialogue choices, highlighted choice, tutorial panel; 0 leaves a text alone): no part, and None, when every index
    is 0 or the game's own"""
    import set_text_colour as stc  # here, not at the top: that module uses this one's check_ips()
    for v, name, least in zip(colours, COLOUR_OPTIONS, (0, stc.YESNO_COLOUR, 0, 0, 0, 0)):
        if v and not least <= v < stc.PALETTE:  # said here, with this tool's option names (the colour tool would say its own)
            raise SystemExit("--colour-%s must be between %d and %d (the palette has %d entries)%s" % (
                name, least, stc.PALETTE - 1, stc.PALETTE, "; the Yes / No options can only be moved to 46 or above" if least else ""))
    own = (stc.DIALOGUE_COLOUR, stc.YESNO_COLOUR, stc.POPUP_COLOUR, stc.CHOICE_COLOUR, 0, stc.TUTORIAL_COLOUR)
    if all(v == 0 or v == o for v, o in zip(colours, own)):
        return None, []
    name, words = stc.colour_words(*colours)  # it stops on an index the palette does not hold
    return ("black" if tuple(colours) == DEFAULT_COLOURS else "colour-" + name[len(stc.PREFIX) + 1:]), words


def bigger_text_words(dialogue, menus, labels, shift=0.0, colours=None):
    """(name of the mod, [(address, original word, new word, what it does)] sorted by address, how many words each part has:
    {"dialogue", "layout text", "program-sized text", "colour"}). `colours` is six palette indices (see colour_part()) or
    None for no colour part."""
    k_labels = sus.factor(labels)[1] if labels else 1.0
    words, counts, parts = [], {}, []
    if dialogue:
        size = int(round(sdf.ORIGINAL * (1.0 + dialogue / 100.0) / k_labels))
        if not sdf.ORIGINAL <= size <= 58:
            raise SystemExit("the dialogue would need label size %d, outside %d..58" % (size, sdf.ORIGINAL))
        if shift and size <= sdf.ORIGINAL:
            raise SystemExit("--shift tells the dialogue's labels apart by a font size above %d, and --dialogue %g under x%g gives %d: "
                             "raise --dialogue or lower --labels" % (sdf.ORIGINAL, dialogue, k_labels, size))
        words += sdf.dialogue_words(size, k_labels, shift=shift)
        counts["dialogue"] = len(words)
        parts.append("dialogue%g" % dialogue)
        if shift:
            parts.append("shift%g" % sdf.check_shift(shift))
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
    colour_name, colour = colour_part(colours) if colours else (None, [])
    counts["colour"] = len(colour)
    if colour_name:
        parts.append(colour_name)
    words += colour
    if not words:
        raise SystemExit("nothing to change: every part is off")
    words.sort(key=lambda w: w[0])
    dup = sorted(set(a for a, _, _, _ in words if sum(1 for w in words if w[0] == a) > 1))
    if dup:
        raise SystemExit("the parts change the same instruction: %s" % ", ".join("main+%x" % a for a in dup))
    return "%s-%s" % (PREFIX, "-".join(parts)), words, counts


def check_name(name):
    """a name of the builder's own for the mod's folder: it has to start with the prefix, so that installing still replaces
    this project's earlier mods, and it has to be a folder's name"""
    if not name.startswith(PREFIX) or name != name.strip() or any(c in name for c in '\\/:*?"<>|'):
        raise SystemExit("--name has to be a folder name that starts with %s, so that installing still replaces this project's earlier mods" % PREFIX)
    return name


def cheat_title(dialogue, menus, labels, colour_name):
    """the cheat's title (under 64 characters): the three sizes, and black when the five texts are black"""
    sizes = "dialogue +%g%%, menus +%g%%, labels +%g%%" % (dialogue, menus, labels)
    for title in ("Bigger text: " + sizes + (", black" if colour_name == "black" else ""), "Bigger text: " + sizes, "Bigger text (see README)"):
        if len(title) < 64:
            return title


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
    ap.add_argument("--shift", type=float, default=DEFAULT_SHIFT, help="start the dialogue's text this many px further left (default %(default)g; whole pixels or sixteenths of them up to 255; 0 leaves it; needs --dialogue)")
    ap.add_argument("--menus", type=float, default=18.75, help="layout text, in steps of 6.25 (default 18.75; 0 leaves it alone)")
    ap.add_argument("--labels", type=float, default=12.5, help="program-sized text, in steps of 6.25 (default 12.5; 0 leaves it alone)")
    ap.add_argument("--no-colour", action="store_true", help="leave every text in the game's colours (default: five texts solid black)")
    for option, help_ in COLOUR_OPTIONS.items():
        ap.add_argument("--colour-" + option, type=int, help=help_)
    ap.add_argument("--name", help="a name of its own for the mod's folder, instead of the one made from the settings (it has to start with %s)" % PREFIX)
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
            raise SystemExit("the only positional argument is 0 (remove the mod); everything else is an option")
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
    if a.shift:
        sdf.check_shift(a.shift)
        if not a.dialogue:
            raise SystemExit("--shift moves the dialogue's text, so it needs --dialogue (give --shift 0 to leave the text where it is; 0 on its own removes the mod)")
    given = [getattr(a, "colour_" + name) for name in COLOUR_OPTIONS]
    colours = tuple(g if g is not None else (0 if a.no_colour else d) for g, d in zip(given, DEFAULT_COLOURS))
    colour_name, _ = colour_part(colours)
    settings_name, words, counts = bigger_text_words(a.dialogue, a.menus, a.labels, a.shift, colours)
    name = check_name(a.name) if a.name else settings_name
    out = os.path.join(ROOT, "dist", name)
    size = ((next(n for a_, _, n, _ in words if a_ == sus.DIALOGUE_SIZE_WORD) >> 5) & 0xFFFF) if a.dialogue else None
    title = cheat_title(a.dialogue, a.menus, a.labels, colour_name)
    edits = ["main+0x%x:%08x:%08x:%s" % (addr, new, old, what) for addr, old, new, what in words]
    cmd = [sys.executable, "-I", os.path.join(HERE, "make_patch.py"), "--main", MAIN, "--out", out, "--title", title, "--force"] + edits
    if a.show:
        cmd += ["--show", a.show]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL if a.quiet else None)
    flat, _ = nso_tools.flat(open(MAIN, "rb").read())
    count = check_ips(os.path.join(out, "mod", "exefs", make_patch.BUILD_ID.upper() + ".ips"), words, flat)
    print("%s: one mod with %d changed instructions (%d for the dialogue, %d for layout text, %d for program-sized text, %d for the colours)." % (
        name, count, counts.get("dialogue", 0), counts["layout text"], counts["program-sized text"], counts["colour"]))
    if size is not None:
        print("Dialogue: label size %d = %+.1f %% (cells of %.1f px instead of %.1f); line pitch 54 px, so three lines stay in the box." % (
            size, (size * sdf.LATIN_FACTOR * k / (sdf.ORIGINAL * sdf.LATIN_FACTOR) - 1.0) * 100.0, size * sdf.LATIN_FACTOR * k, sdf.ORIGINAL * sdf.LATIN_FACTOR))
    elif k != 1.0:
        print("Dialogue: no size of its own, but it is sized by the same routine as the other text, so it is drawn x%g with the game's own "
              "line spacing (a third line may then run under the border of the box; --dialogue adds the line pitch fix)." % k)
    print("Menus (layout text) x%g; other text (Yes / No boxes, pop-ups, labels) x%g." % (sus.factor(a.menus)[1] if a.menus else 1.0, k))
    if a.shift:
        print("The dialogue's text starts %g px further left (ink at x = %g instead of 387 in 1080p; the box's ornament ends at about 254). "
              "Other labels and languages are not moved." % (a.shift, 387 - a.shift))
    if colour_name:
        import set_text_colour as stc
        texts = ("dialogue", "Yes / No window", "notice pop-up", "dialogue choices", "highlighted dialogue choice", "tutorial panel")
        print("Colours, as palette indices (the game's own are 8 for the dialogue and 46 for the others): %s." % ", ".join(
            "%s for the %s" % (v or "unchanged", t) for v, t in zip(colours, texts)))
        print("The glow over the selected Yes / No option is drawn over its text, so that text keeps a tint of it; the highlighted dialogue "
              "choice keeps its%s gradient." % (" new colour instead of" if colours[4] else " yellow-to-orange"))
    else:
        print("Text colours: as the game has them.")
    print("Boxes and positions stay where they are, so where there is no room the bigger text overflows or is cut off.")
    if a.build_only:
        return
    if not os.path.isdir(load_dir):
        raise SystemExit("Eden's mod folder for the game was not found: %s (use --eden-dir)" % load_dir)
    for d in installed:
        shutil.rmtree(os.path.join(load_dir, d))
    shutil.copytree(os.path.join(out, "mod"), os.path.join(load_dir, name))
    print("Installed in Eden: %s" % os.path.join(load_dir, name))
    print("It replaces every earlier mod of this project in that folder; start the game again to see it.")


if __name__ == "__main__":
    main()
