"""Build a release of the dialogue font mod: one zip per platform.

    py -I make_release.py --version 1.0.0 [--sizes 52] [--out releases]

Every size is built with set_dialogue_font.py --build-only into dist/FE3H-dialogue-font-size<N>/. Then, for each
size and platform, <out>/v<version>/ gets a zip (the first size is the default; only +30 %, size 52, is released):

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

Every README.txt says what its zip is, how to install it there, what was tested where and what is not solved at that
size; the share of dialogue lines that reach the portrait's frame is computed by line_reach.py when the script data is
at hand (extract/core/entry_1.bin). The zips are reproducible: the same inputs give the same bytes.
tools/check_release.py checks a release folder."""
import argparse
import os
import subprocess
import sys
import textwrap
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)  # -I leaves the script's folder out of the path
import line_reach  # noqa: E402
import make_patch  # noqa: E402

TITLE_ID, BUILD_ID, BUILD_ID16 = make_patch.TITLE_ID, make_patch.BUILD_ID.upper(), make_patch.BUILD_ID[:16].lower()
IPS, CHEAT = BUILD_ID + ".ips", BUILD_ID16 + ".txt"
DEFAULT_SIZES = (52,)
PLATFORMS = ("eden", "atmosphere")
PLATFORM_NAMES = {"eden": "Eden (Windows, Android) and Peanuts Native (Android)", "atmosphere": "a modded console (Atmosphère)"}
TEXT_DATA = os.path.join(ROOT, "extract", "core", "entry_1.bin")
TESTED = {
    "eden": ("Tested in the Eden emulator, in game: on a Windows PC at +15 % and +25 %, on an Android device at +30 %."),
    "peanuts": ("Seen working on one Android device at +30 %: this zip added as a mod under \"Mods & Cheats\" and built in with\n"
                "\"Build with mods\". Added as a cheat file on its own, an earlier package crashed the game at the first\n"
                "dialogue page."),
    "atmosphere": ("Seen working on one modded console (a Switch Lite with Atmosphere) at +30 %, with the patch in\n"
                   "exefs_patches, where this zip puts it. In contents/<title ID>/exefs it did nothing, because Atmosphere\n"
                   "ignores IPS files there."),
}


def percent(size):
    return size * line_reach.LATIN_FACTOR / (line_reach.ORIGINAL * line_reach.LATIN_FACTOR) - 1.0


def zip_name(version, size, platform):
    return "FE3H-dialogue-font-v%s-%dpct-%s.zip" % (version, round(percent(size) * 100), platform)


def edits_of(size):
    """the edit list printed in the build's README.txt"""
    read = open(os.path.join(ROOT, "dist", "FE3H-dialogue-font-size%d" % size, "README.txt"), encoding="utf-8").read()
    return [ln for ln in read.splitlines() if ln.startswith("  main+0x")]


def install_eden(folder):
    return [
        "Eden (Windows, Android)",
        "  1. Copy the folder \"%s\" next to this file into the game's mod folder:" % folder,
        "       Windows:   %%APPDATA%%\\eden\\load\\%s\\" % TITLE_ID,
        "       Android:   the same folder inside Eden's user data folder on the device",
        "     so that it holds %s\\exefs and %s\\cheats." % (folder, folder),
        "  2. Keep only one FE3H-dialogue-font folder there, or switch the others off in the game's add-ons window.",
        "  3. Start the game again: the size is read when the game builds its dialogue windows.",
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


def install_atmosphere():
    return [
        "Modded console (Atmosphere)",
        "  1. Copy the folder \"atmosphere\" next to this file to the root of the SD card, so that it merges with the",
        "     \"atmosphere\" folder that is already there. It adds two files:",
        "       atmosphere\\exefs_patches\\FE3H-dialogue-font\\%s" % IPS,
        "       atmosphere\\contents\\%s\\cheats\\%s" % (TITLE_ID, CHEAT),
        "  2. Close the game completely if it is open, then start it. The exefs_patches file is applied by itself at",
        "     every start of the game: that one is the mod.",
        "     Atmosphere reads IPS patches only from atmosphere\\exefs_patches\\<any folder>\\. A copy in",
        "     atmosphere\\contents\\<title ID>\\exefs\\ is ignored (that folder is for replacement program modules).",
        "  3. The cheat file holds the same edits and is not needed. Where Atmosphere starts cheats switched off it does",
        "     nothing; where they start on, it finds the words already in place and changes nothing.",
        "",
        "To remove it: delete those two files again."]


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
        out += install_eden(folder)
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
            w("  At this size (+%s %%), %.1f %% of the dialogue lines reach the frame: %.1f %% of them by more than 40 px" % (
                pct(size), 100.0 * r["touch"] / r["total"], 100.0 * r["over40"] / r["total"]))
            w("  (two or three characters), %s by more than 100 px; the longest line by %.0f px." % (
                "%.1f %%" % (100.0 * r["over100"] / r["total"]) if r["over100"] else "none", r["longest"] - line_reach.FRAME[0]))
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
    edits = edits_of(size)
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


def members(size, platform, text):
    """[(name in the zip, bytes)] of one zip"""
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
    ap.add_argument("--version", required=True, help="e.g. 1.0.0")
    ap.add_argument("--size", type=int, action="append", help="integer font size to include; repeatable (default 52; the first is the default)")
    ap.add_argument("--out", default=os.path.join(ROOT, "releases"), help="folder; the zips go to <out>/v<version>")
    a = ap.parse_args()
    sizes = a.size or list(DEFAULT_SIZES)
    for n in sizes:
        subprocess.run([sys.executable, "-I", os.path.join(HERE, "set_dialogue_font.py"), "--size", str(n), "--build-only", "--quiet"], check=True)
    reach = {}
    if os.path.isfile(TEXT_DATA):
        _, _, lines = line_reach.load(TEXT_DATA)
        reach = dict((n, line_reach.reach(lines, n)) for n in sizes)
    out = os.path.join(a.out, "v" + a.version.lstrip("v"))   # releases/v1.0.0, like the git tag
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):   # only this release's own zips go; whatever else lies there stays
        if f.startswith("FE3H-dialogue-font-v%s-" % a.version) and f.endswith(".zip"):
            os.remove(os.path.join(out, f))
    for n in sizes:
        for platform in PLATFORMS:
            path = os.path.join(out, zip_name(a.version, n, platform))
            files = members(n, platform, readme(a.version, n, sizes, platform, reach).replace("\n", "\r\n").encode("utf-8"))
            write_zip(path, files)
            print("wrote %s (%d files, %.0f KB)" % (os.path.relpath(path, ROOT), len(files), os.path.getsize(path) / 1024))


if __name__ == "__main__":
    main()
