"""Build a release: one zip per platform.

    py -I make_release.py --version 1.0.1 [--dialogue 30] [--menus 18.75] [--labels 12.5] [--out releases]
    py -I make_release.py --version 1.0.0 --dialogue-only [--sizes 52] [--out releases]

The default is the mod for all text (version 1.0.1 on), built with set_bigger_text.py --build-only into
dist/FE3H-bigger-text-dialogue<D>-menus<M>-labels<L>/. <out>/v<version>/ gets:

    FE3H-bigger-text-v<version>-eden.zip          <mod folder>/exefs, /cheats and README.txt
    FE3H-bigger-text-v<version>-atmosphere.zip    atmosphere/exefs_patches/FE3H-bigger-text/<build id>.ips,
                                                 atmosphere/contents/<title id>/cheats/<build id>.txt, README.txt

With --dialogue-only the release holds the dialogue font mod alone, as version 1.0.0 did. Every size is built with
set_dialogue_font.py --build-only into dist/FE3H-dialogue-font-size<N>/ and, for each size and platform, <out>/v<version>/
gets a zip (the first size is the default; only +30 %, size 52, was released):

    FE3H-dialogue-font-v<version>-<percent>pct-eden.zip         FE3H-dialogue-font-size<N>/exefs, /cheats and README.txt
    FE3H-dialogue-font-v<version>-<percent>pct-atmosphere.zip   atmosphere/exefs_patches/FE3H-dialogue-font/<build id>.ips,
                                                                atmosphere/contents/<title id>/cheats/<build id>.txt, README.txt

Atmosphère applies IPS patches only from atmosphere/exefs_patches/<any folder>/<build id>.ips (its loader: ldr_patcher.cpp
hands "exefs_patches" to ams::patcher::LocateAndApplyIpsPatchesToModule, which walks /atmosphere/<dir>/<*>/<*>.ips; the
patch file's name is the program's build ID with trailing zeros, in either case). atmosphere/contents/<title id>/exefs/
is an overlay for replacement modules and .stub files (fs_code.cpp), not a place for IPS files: a patch there is ignored.
The Atmosphère zip therefore has the SD card's `atmosphere` folder inside it.

The Eden zip is also the one for Peanuts Native, which takes an Eden-layout folder or zip as a mod. Peanuts does not
emulate the game's code: it rewrites the program once, when the game is built, into code that runs on the phone. There
the zip is added under "Mods & Cheats" and "Build with mods" applies the IPS patch before the rewrite. The cheat file
inside the mod belongs to it and is used only together with that build, where it has nothing left to change; a cheat
added on its own overwrites instructions in the rewritten program instead, and that crashed the game at the first
dialogue page.

Every README.txt says what its zip is, how to install it there, what was tested where and what is not solved; the share
of dialogue lines that reach the portrait's frame is computed by line_reach.py when the script data is at hand
(extract/core/entry_1.bin). The zips are reproducible: the same inputs give the same bytes.
tools/check_release.py checks a release folder."""
import argparse
import os
import struct
import subprocess
import sys
import textwrap
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)  # -I leaves the script's folder out of the path
import line_reach  # noqa: E402
import make_patch  # noqa: E402
import set_bigger_text  # noqa: E402
import set_dialogue_font  # noqa: E402
import set_ui_scale  # noqa: E402

TITLE_ID, BUILD_ID, BUILD_ID16 = make_patch.TITLE_ID, make_patch.BUILD_ID.upper(), make_patch.BUILD_ID[:16].lower()
IPS, CHEAT = BUILD_ID + ".ips", BUILD_ID16 + ".txt"
DEFAULT_SIZES = (52,)
DEFAULTS = (30.0, 18.75, 12.5)  # the mod for all text: dialogue, layout text, program-sized text, in percent
PLATFORMS = ("eden", "atmosphere")
PLATFORM_NAMES = {"eden": "Eden (Windows, Android) and Peanuts Native (Android)", "atmosphere": "a modded console (Atmosphère)"}
TEXT_DATA = os.path.join(ROOT, "extract", "core", "entry_1.bin")
REPOSITORY = "https://github.com/SDCVO/FE3H-bigger-font"
TESTED = {
    "eden": ("Tested in the Eden emulator, in game: on a Windows PC at +15 % and +25 %, on an Android device at +30 %."),
    "peanuts": ("Seen working on one Android device at +30 %: this zip added as a mod under \"Mods & Cheats\" and built in with\n"
                "\"Build with mods\". Added as a cheat file on its own, an earlier package crashed the game at the first\n"
                "dialogue page."),
    "atmosphere": ("Seen working on one modded console (a Switch Lite with Atmosphere) at +30 %, with the patch in\n"
                   "exefs_patches, where this zip puts it. In contents/<title ID>/exefs it did nothing, because Atmosphere\n"
                   "ignores IPS files there."),
}
TESTED_TEXT = {
    "eden": ("Seen working in the Eden emulator on a Windows PC, in English, in game: menus and other interface text\n"
             "bigger, the Yes / No box of a dialogue, and the notice on the title screen. The dialogue is as in version\n"
             "1.0.0 (cells of 54.3 px instead of 54.6 px), which was also seen working on an Android device."),
    "peanuts": ("Version 1.0.0, whose 29 dialogue edits are part of this mod, was seen working on one Android device,\n"
                "added as a mod under \"Mods & Cheats\" and built in with \"Build with mods\". The five edits for the other\n"
                "text are not tested on Peanuts yet."),
    "atmosphere": ("Version 1.0.0, whose 29 dialogue edits are part of this mod, was seen working on one modded console\n"
                   "(a Switch Lite) with its patch in exefs_patches, where this zip puts it. This version, with the five\n"
                   "edits for the other text, is not tested on a console yet."),
}


def percent(size):
    return size * line_reach.LATIN_FACTOR / (line_reach.ORIGINAL * line_reach.LATIN_FACTOR) - 1.0


g = lambda v: "%g" % v  # a number without trailing zeros: 30, 18.75, 12.5


def zip_name(version, size, platform):
    return "FE3H-dialogue-font-v%s-%dpct-%s.zip" % (version, round(percent(size) * 100), platform)


def text_zip_name(version, platform):
    return "FE3H-bigger-text-v%s-%s.zip" % (version, platform)


def edits_of(readme_path):
    """the edit list printed in a build's README.txt"""
    read = open(readme_path, encoding="utf-8").read()
    return [ln for ln in read.splitlines() if ln.startswith("  main+0x")]


def text_figures(dialogue, menus, labels):
    """what a build for all text contains: folder name, label size, the three factors, the pitch the fix aims at and
    what each part adds to the word count"""
    name, words, counts = set_bigger_text.bigger_text_words(dialogue, menus, labels)
    new = dict((a, n) for a, o, n, what in words)
    size = (new[set_ui_scale.DIALOGUE_SIZE_WORD] >> 5) & 0xFFFF if dialogue else set_dialogue_font.ORIGINAL
    k_labels = set_ui_scale.factor(labels)[1] if labels else 1.0
    k_menus = set_ui_scale.factor(menus)[1] if menus else 1.0
    fix = set_dialogue_font.pitch_fix(set_dialogue_font.PITCH / k_labels)
    constant = next(n for a, o, n in fix if a == set_dialogue_font.PITCH_WORD)   # movz w10, #high half, lsl #16
    base = struct.unpack("<f", struct.pack("<I", ((constant >> 5) & 0xFFFF) << 16))[0]
    return {"folder": name, "size": size, "k_dialogue": k_labels, "cell": size * set_dialogue_font.LATIN_FACTOR * k_labels,
            "dialogue_pct": (size * k_labels / set_dialogue_font.ORIGINAL - 1.0) * 100.0, "k_menus": k_menus, "k_labels": k_labels,
            "pitch_base": base, "counts": counts, "total": len(words)}


def install_eden(folder, step2, start, holds=None):
    return [
        "Eden (Windows, Android)",
        "  1. Copy the folder \"%s\" next to this file into the game's mod folder:" % folder,
        "       Windows:   %%APPDATA%%\\eden\\load\\%s\\" % TITLE_ID,
        "       Android:   the same folder inside Eden's user data folder on the device",
        holds or "     so that it holds %s\\exefs and %s\\cheats." % (folder, folder),
    ] + step2 + [
        "  3. Start the game again: %s." % start,
        "",
        "To remove it: delete the folder from the mod folder."]


def install_peanuts(folder):
    return [
        "Peanuts Native (Android)",
        "  This zip goes in as a mod, in the layout Eden uses; Peanuts takes it as it is.",
        "  1. If the cheat file of this mod (%s) is among the game's cheats on its own, switch it off or" % CHEAT,
        "     delete it. A cheat added by itself is not how this mod goes in: it crashes the game at the first",
        "     dialogue page.",
        "  2. Hold the game's cover until its page opens. Open \"Mods & Cheats\" (on a narrow screen: the \"Game\" tab,",
        "     then \"Mods & Cheats\") and pick \"Mods\" at its top.",
        "  3. Tap \"Add\" and pick this zip file (or its extracted folder \"%s\"). The mod appears in the list," % folder,
        "     turned on, as \"Code: needs a build with mods\".",
        "  4. The app now builds the game with the mod in it by itself. The \"Build with mods\" row in the same section shows",
        "     the progress, then \"Ready\" (or \"Failed\" with its reason: tap the row to read it). Keep the app open meanwhile.",
        "  5. Start the game. Until that row reads \"Ready\", the game starts without the mod.",
        "     The cheat file in this mod's folder belongs to the mod: Peanuts uses it only together with the built game,",
        "     where it has nothing left to change. Do not add it as a cheat on its own.",
        "     After the game itself is rebuilt or the app is updated, tap \"Rebuild with mods\".",
        "",
        "To remove it: switch the mod off, or tap the bin at the end of its row."]


def install_atmosphere(patch_folder="FE3H-dialogue-font", notes=()):
    return [
        "Modded console (Atmosphere)",
        "  1. Copy the folder \"atmosphere\" next to this file to the root of the SD card, so that it merges with the",
        "     \"atmosphere\" folder that is already there. It adds two files:",
        "       atmosphere\\exefs_patches\\%s\\%s" % (patch_folder, IPS),
        "       atmosphere\\contents\\%s\\cheats\\%s" % (TITLE_ID, CHEAT),
    ] + list(notes) + [
        "  2. Close the game completely if it is open, then start it. The exefs_patches file is applied by itself at",
        "     every start of the game: that one is the mod.",
        "     Atmosphere reads IPS patches only from atmosphere\\exefs_patches\\<any folder>\\. A copy in",
        "     atmosphere\\contents\\<title ID>\\exefs\\ is ignored (that folder is for replacement program modules).",
        "  3. The cheat file holds the same edits and is not needed. Where Atmosphere starts cheats switched off it does",
        "     nothing; where they start on, it finds the words already in place and changes nothing.",
        "",
        "To remove it: delete those two files again."]


def reach_lines(r, pct):
    """the paragraph on the dialogue lines that reach the portrait's frame, for one size"""
    return [
        "  At this size (+%s %%), %.1f %% of the dialogue lines reach the frame: %.1f %% of them by more than 40 px" % (
            pct, 100.0 * r["touch"] / r["total"], 100.0 * r["over40"] / r["total"]),
        "  (two or three characters), %s by more than 100 px; the longest line by %.0f px." % (
            "%.1f %%" % (100.0 * r["over100"] / r["total"]) if r["over100"] else "none", r["longest"] - line_reach.FRAME[0]),
    ]


def readme(version, size, sizes, platform, reach):
    pct = lambda n: "%d" % round(percent(n) * 100)
    folder = "FE3H-dialogue-font-size%d" % size
    out = []
    w = lambda s = "": out.append(s)
    w("Fire Emblem: Three Houses - bigger dialogue text")
    w("Version %s: +%s %%, for %s" % (version, pct(size), PLATFORM_NAMES[platform]))
    w("=" * 98)
    w()
    w("WHAT IT DOES")
    w()
    w("The dialogue text is drawn %s %% larger than in the original game, and the lines sit closer together, so" % pct(size))
    w("that a page of three lines still fits inside the dialogue box. Nothing else is touched: the name plate,")
    w("the hints under the box, menus and every other piece of text stay as they are. The save file is not")
    w("touched either.")
    others = [n for n in sizes if n != size]
    if others:
        w()
        w(textwrap.fill("This release also has " + " and ".join("+%s %% (size %d)" % (pct(n), n) for n in others)
                        + ", each as its own zip. To use another size, install that one instead of this one and start the game again.", 98))
    w()
    w("REQUIREMENTS")
    w()
    w("  Fire Emblem: Three Houses with update 1.2.0, made for its English version. The other European languages")
    w("  (French, German, Italian, Spanish) take the same road through the program, so it should work there too, but")
    w("  nobody has tried, and their lines are longer, so more of them reach the portrait.")
    w("  The program of that update has the build id %s. On any other version of the game the edits" % BUILD_ID.lower())
    w("  would fall on different instructions: do not use it there.")
    w("  Not for Japanese, Chinese or Korean (see \"Known limitations\").")
    w()
    w("INSTALL")
    w()
    if platform == "eden":
        w("What this zip holds: the mod folder \"%s\" with the patch (exefs) and the cheat (cheats) in it." % folder)
        w()
        out += install_eden(folder, ["  2. Keep only one FE3H-dialogue-font folder there, or switch the others off in the game's add-ons window."],
                            "the size is read when the game builds its dialogue windows")
        w()
        out += install_peanuts(folder)
        w()
        w("Use one size at a time and, in Peanuts, one mod of this kind at a time.")
    else:
        w("What this zip holds: an \"atmosphere\" folder to copy to the root of the SD card. It adds the patch")
        w("                           (\"exefs_patches/FE3H-dialogue-font\") and a cheat file (\"contents/%s/cheats\")." % TITLE_ID)
        w()
        out += install_atmosphere()
    w()
    for system in (("eden", "peanuts") if platform == "eden" else ("atmosphere",)):
        w(TESTED[system])
        w()
    w("KNOWN LIMITATIONS")
    w()
    w("  Long lines reach the portrait. The dialogue does not wrap text by itself: every line is exactly as")
    w("  long as its words, and the English text has lines of up to 65 characters. In the original game the")
    w("  longest line ends about 90 px (at 1080p) before the frame of the portrait on the right. Bigger text")
    w("  makes every line longer, so the long ones run into that frame.")
    w()
    if reach:
        r = reach[size]
        if r["touch"]:
            out += reach_lines(r, pct(size))
        else:
            w("  At this size (+%s %%) no dialogue line reaches the frame." % pct(size))
        if others:
            w("  For comparison, in this release:")
            for n in others:
                w("    +%s %% (size %d): %.1f %% of the lines reach the frame." % (pct(n), n, 100.0 * reach[n]["touch"] / reach[n]["total"]))
            w("    The original game: none.")
        w()
        w("  Counted from the widths of the game's glyphs ({:,} dialogue lines): estimates, not something seen in".format(r["total"]))
        w("  game. Pages without a portrait have more room there.")
    else:
        w("  At +30 %% (size 52) about a fifth of the dialogue lines reach the frame, a seventh of them by more than")
        w("  40 px (about two characters).")
        w("  Counted from the widths of the game's glyphs: estimates, not something seen in game.")
    w()
    w("  Japanese, Chinese, Korean: the text gets bigger there too, but the narrower line distance is made")
    w("  for the European languages only; there a third line would run under the lower border of the box.")
    w()
    w("  Not checked: the dialogue log and other text the game draws with the same windows.")
    w()
    w("HOW IT IS MADE")
    w()
    edits = edits_of(os.path.join(ROOT, "dist", "FE3H-dialogue-font-size%d" % size, "README.txt"))
    w("The mod changes %d instruction words (4 bytes each) of the game program \"main\" of update 1.2.0: two that" % len(edits))
    w("load the dialogue font size (40 -> %d), and %d in the routine that draws a dialogue page, which make the" % (size, len(edits) - 2))
    w("extra distance between lines min(12, 54 - cell) px instead of a fixed 12 px, so that lines stay 54 px apart")
    w("at every size. They are stored twice, as an IPS patch for the program (exefs) and as a cheat that writes")
    w("the same words into memory (cheats); both together change nothing more than one of them.")
    if platform == "eden":
        w("Peanuts builds the IPS patch into the game and uses the cheat only together with that build.")
    w()
    w("EDITS OF THIS SIZE, addresses relative to the start of \"main\"")
    w()
    out += edits
    w()
    out[2] = "=" * max(len(s) for s in out if not s.startswith("  main+"))   # the rule under the title: as long as the widest line
    return "\n".join(out) + "\n"


def text_title(version, platform):
    """the second line of the README of a release for all text"""
    return "Version %s for %s" % (version, PLATFORM_NAMES[platform])


def text_readme(version, f, platform, reach):
    """the README.txt of a zip for all text; f = text_figures(...)"""
    folder, size, counts = f["folder"], f["size"], f["counts"]
    dialogue_pct = round(f["dialogue_pct"], 1)
    menus_pct, other_pct = round((f["k_menus"] - 1.0) * 100.0, 2), round((f["k_labels"] - 1.0) * 100.0, 2)
    cell = g(round(f["cell"], 1))
    n_dialogue = counts.get("dialogue", 0)
    out = []
    w = lambda s = "": out.append(s)
    para = lambda s, indent = "  ": out.extend(textwrap.fill(s, 98, initial_indent=indent, subsequent_indent=indent).splitlines())
    item = lambda head, s: out.extend(textwrap.fill(s, 98, initial_indent="  %-15s" % head, subsequent_indent=" " * 17).splitlines())
    w("Fire Emblem: Three Houses - bigger text: the dialogue, menus and the rest of the interface")
    w(text_title(version, platform))
    w("=" * 98)
    w()
    w("WHAT IT DOES")
    w()
    w("The mod makes the text of the game bigger. It has these parts:")
    w()
    if n_dialogue:
        item("Dialogue", "%s %% larger than in the original game: glyph cells of %s px instead of 42 px (at 1080p). The lines sit "
                        "closer together, so that a page of three lines still fits inside the dialogue box." % (g(dialogue_pct), cell))
    if counts["layout text"]:
        item("Menus", "%s %% larger: the text that the game takes from its layout files (most menus, the battle HUD)." % g(menus_pct))
    if counts["program-sized text"]:
        item("Other text", "%s %% larger: what the program sizes by itself, such as the Yes / No box of a dialogue and the notice on "
                          "the title screen.%s" % (g(other_pct), " The dialogue is sized the same way; its figure above counts this in."
                          if n_dialogue else ""))
    w()
    para("Windows, buttons, columns and positions stay where they are: only the text grows (see \"Known limitations\"). The save "
         "file is not touched.%s" % (" Version 1.0.0 enlarged the dialogue only; all of its edits are part of this mod." if n_dialogue else ""), "")
    w()
    w("REQUIREMENTS")
    w()
    para("Fire Emblem: Three Houses with update 1.2.0, made for its English version. The other European languages (French, German, "
         "Italian, Spanish) take the same road through the program, so it should work there too, but nobody has tried, and their "
         "lines are longer, so more of them reach the portrait.")
    para("The program of that update has the build id %s. On any other version of the game the edits would fall on different "
         "instructions: do not use it there." % BUILD_ID.lower())
    para("Not for Japanese, Chinese or Korean (see \"Known limitations\").")
    w()
    w("INSTALL")
    w()
    older = "its edits are part of this mod" if n_dialogue else "keep one mod of this kind at a time"
    if platform == "eden":
        w("What this zip holds: the mod folder \"%s\" with the patch (exefs) and the cheat (cheats) in it." % folder)
        w()
        out += install_eden(folder, [
            "  2. If the dialogue font mod of version 1.0.0 is still there (a folder whose name starts with",
            "     FE3H-dialogue-font), delete it, or switch it off in the game's add-ons window: %s." % older,
            "     Keep only one FE3H-bigger-text folder.",
        ], "the sizes are read when the game builds its text windows", holds="     so that it holds the folders exefs and cheats.")
        w()
        out += install_peanuts(folder)
        w()
        para("In Peanuts, keep one mod of this kind at a time: switch the dialogue font mod of version 1.0.0 off if it is there.", "")
    else:
        para("What this zip holds: an \"atmosphere\" folder to copy to the root of the SD card. It adds the patch "
             "(\"exefs_patches/FE3H-bigger-text\") and a cheat file (\"contents/%s/cheats\")." % TITLE_ID, "")
        w()
        out += install_atmosphere("FE3H-bigger-text", [
            "     The cheat file has the same name as the one of version 1.0.0 and replaces it. If that version's patch is",
            "     still in atmosphere\\exefs_patches\\FE3H-dialogue-font\\, delete that folder: %s." % older,
        ])
    w()
    for system in (("eden", "peanuts") if platform == "eden" else ("atmosphere",)):
        w(TESTED_TEXT[system])
        w()
    w("KNOWN LIMITATIONS")
    w()
    para("Long lines reach the portrait. The dialogue does not wrap text by itself: every line is exactly as long as its words, "
         "and the English text has lines of up to 65 characters. In the original game the longest line ends about 90 px (at "
         "1080p) before the frame of the portrait on the right. Bigger text makes every line longer, so the long ones run into "
         "that frame.")
    w()
    if reach:
        out += reach_lines(reach, g(dialogue_pct))
        w()
        para("Counted from the widths of the game's glyphs ({:,} dialogue lines): estimates, not something seen in game. Pages "
             "without a portrait have more room there.".format(reach["total"]))
    else:
        para("At this size about a fifth of the dialogue lines reach the frame, a seventh of them by more than 40 px. Counted "
             "from the widths of the game's glyphs: estimates, not something seen in game.")
    w()
    if counts["layout text"] or counts["program-sized text"]:
        para("Boxes do not grow. Only the text is enlarged; windows, buttons, columns and positions stay where they are, so where "
             "the layout has no room the bigger text runs past an edge or is cut off. Seen in game: on the notice of the title "
             "screen the longest line passes the frame of its window by about 10 px. Which other screens have such places has "
             "not been surveyed. A single-line label inside a frame that the program draws shrinks back to fit instead, so a "
             "long one stays small. The tools in the repository (%s) build a version with 6.25 %% for this kind of text." % REPOSITORY)
        w()
    para("Japanese, Chinese, Korean: the text gets bigger there too, but the narrower line distance is made for the European "
         "languages only; there a third line would run under the lower border of the box.")
    w()
    para("Not checked: the dialogue log and other text the game draws with the same windows.")
    w()
    w("HOW IT IS MADE")
    w()
    edits = edits_of(os.path.join(ROOT, "dist", folder, "README.txt"))
    w("The mod changes %d instruction words (4 bytes each) of the game program \"main\" of update 1.2.0:" % len(edits))
    if n_dialogue:
        w("  - 2 load the dialogue font size: 40 becomes %d;" % size)
    if n_dialogue > 2:
        w("  - %d are in the routine that draws a dialogue page. The extra distance between lines becomes min(12, %s - cell) px" % (
            n_dialogue - 2, g(f["pitch_base"])))
        w("    instead of a fixed 12 px, so that lines stay %g px apart;" % set_dialogue_font.PITCH)
    if counts["layout text"]:
        w("  - %d are in the initialisation of text panes of layout files: the pane's font size is multiplied by %s before" % (
            counts["layout text"], g(f["k_menus"])))
        w("    it is stored, and everything that reads it afterwards follows;")
    if counts["program-sized text"]:
        w("  - %d are in the routine through which the program sizes all its other text, the dialogue included: its scale" % counts["program-sized text"])
        w("    factor 1.0 becomes %s.%s" % (g(f["k_labels"]), " That factor turns the dialogue's %d into cells of %s px." % (size, cell)
                                           if n_dialogue and f["k_dialogue"] != 1.0 else ""))
    para("They are stored twice, as an IPS patch for the program (exefs) and as a cheat that writes the same words into memory "
         "(cheats); both together change nothing more than one of them." + (
             " Peanuts builds the IPS patch into the game and uses the cheat only together with that build." if platform == "eden" else ""), "")
    w()
    w("EDITS, addresses relative to the start of \"main\"")
    w()
    out += edits
    w()
    out[2] = "=" * max(len(x) for s in out for x in s.split("\n") if not x.startswith("  main+"))   # the rule under the title: as wide as the widest line
    return "\n".join(out) + "\n"


def members(size, platform, text):
    """[(name in the zip, bytes)] of one zip of the dialogue font mod"""
    mod = os.path.join(ROOT, "dist", "FE3H-dialogue-font-size%d" % size, "mod")
    if platform == "eden":
        files = [("FE3H-dialogue-font-size%d/exefs/" % size + IPS, os.path.join(mod, "exefs", IPS)),
                 ("FE3H-dialogue-font-size%d/cheats/" % size + CHEAT, os.path.join(mod, "cheats", CHEAT)),
                 ("FE3H-dialogue-font-size%d/README.txt" % size, None)]
    else:   # the SD card's own layout: the patch where Atmosphere's loader looks, the cheat with the title's cheats
        files = [("atmosphere/exefs_patches/FE3H-dialogue-font/" + IPS, os.path.join(mod, "exefs", IPS)),
                 ("atmosphere/contents/%s/cheats/" % TITLE_ID + CHEAT, os.path.join(mod, "cheats", CHEAT)),
                 ("README.txt", None)]
    return [(name, text if path is None else open(path, "rb").read()) for name, path in files]


def text_members(f, platform, text):
    """[(name in the zip, bytes)] of one zip of the mod for all text"""
    mod = os.path.join(ROOT, "dist", f["folder"], "mod")
    if platform == "eden":
        files = [(f["folder"] + "/exefs/" + IPS, os.path.join(mod, "exefs", IPS)),
                 (f["folder"] + "/cheats/" + CHEAT, os.path.join(mod, "cheats", CHEAT)),
                 (f["folder"] + "/README.txt", None)]
    else:   # the SD card's own layout: the patch where Atmosphere's loader looks, the cheat with the title's cheats
        files = [("atmosphere/exefs_patches/FE3H-bigger-text/" + IPS, os.path.join(mod, "exefs", IPS)),
                 ("atmosphere/contents/%s/cheats/" % TITLE_ID + CHEAT, os.path.join(mod, "cheats", CHEAT)),
                 ("README.txt", None)]
    return [(name, text if path is None else open(path, "rb").read()) for name, path in files]


def write_zip(path, files):
    """a zip whose bytes only depend on its files (fixed order, time stamp and attributes)"""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in sorted(files):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, data)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", required=True, help="e.g. 1.0.1")
    ap.add_argument("--dialogue-only", action="store_true", help="the dialogue font mod alone, as version 1.0.0")
    ap.add_argument("--size", type=int, action="append", help="(--dialogue-only) integer font size to include; repeatable (default 52; the first is the default)")
    ap.add_argument("--dialogue", type=float, default=DEFAULTS[0], help="the dialogue, in percent (default %(default)g)")
    ap.add_argument("--menus", type=float, default=DEFAULTS[1], help="layout text, in steps of 6.25 (default %(default)g; 0 leaves it alone)")
    ap.add_argument("--labels", type=float, default=DEFAULTS[2], help="text the program sizes itself, in steps of 6.25 (default %(default)g; 0 leaves it alone)")
    ap.add_argument("--out", default=os.path.join(ROOT, "releases"), help="folder; the zips go to <out>/v<version>")
    a = ap.parse_args()
    out = os.path.join(a.out, "v" + a.version.lstrip("v"))   # releases/v1.0.0, like the git tag
    os.makedirs(out, exist_ok=True)
    lines = []
    if os.path.isfile(TEXT_DATA):
        _, _, lines = line_reach.load(TEXT_DATA)
    if not a.dialogue_only:
        subprocess.run([sys.executable, "-I", os.path.join(HERE, "set_bigger_text.py"), "--build-only", "--quiet",
                        "--dialogue", g(a.dialogue), "--menus", g(a.menus), "--labels", g(a.labels)], check=True)
        f = text_figures(a.dialogue, a.menus, a.labels)
        r = line_reach.reach(lines, f["size"] * f["k_dialogue"]) if lines else None   # the dialogue's drawn size
        for old in os.listdir(out):   # only this release's own zips go; whatever else lies there stays
            if old.startswith("FE3H-bigger-text-v%s-" % a.version) and old.endswith(".zip"):
                os.remove(os.path.join(out, old))
        for platform in PLATFORMS:
            path = os.path.join(out, text_zip_name(a.version, platform))
            files = text_members(f, platform, text_readme(a.version, f, platform, r).replace("\n", "\r\n").encode("utf-8"))
            write_zip(path, files)
            print("wrote %s (%d files, %.0f KB)" % (os.path.relpath(path, ROOT), len(files), os.path.getsize(path) / 1024))
        return
    sizes = a.size or list(DEFAULT_SIZES)
    for n in sizes:   # the factor is given, so that the build does not depend on what is installed in the emulator
        subprocess.run([sys.executable, "-I", os.path.join(HERE, "set_dialogue_font.py"), "--size", str(n), "--build-only", "--quiet", "--ui-scale", "1"], check=True)
    reach = dict((n, line_reach.reach(lines, n)) for n in sizes) if lines else {}
    for old in os.listdir(out):   # only this release's own zips go; whatever else lies there stays
        if old.startswith("FE3H-dialogue-font-v%s-" % a.version) and old.endswith(".zip"):
            os.remove(os.path.join(out, old))
    for n in sizes:
        for platform in PLATFORMS:
            path = os.path.join(out, zip_name(a.version, n, platform))
            files = members(n, platform, readme(a.version, n, sizes, platform, reach).replace("\n", "\r\n").encode("utf-8"))
            write_zip(path, files)
            print("wrote %s (%d files, %.0f KB)" % (os.path.relpath(path, ROOT), len(files), os.path.getsize(path) / 1024))


if __name__ == "__main__":
    main()
