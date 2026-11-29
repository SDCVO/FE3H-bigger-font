"""Check a release built by make_release.py: a folder of zips, one per platform (and, for the dialogue font mod alone, per size).

    py -I check_release.py releases/v1.0.2 [--main extract/exefs_update/main] [--dialogue 30 --menus 18.75 --labels 12.5]
    py -I check_release.py releases/v1.0.1 [--main extract/exefs_update/main] [--dialogue 30 --menus 18.75 --labels 12.5]
    py -I check_release.py releases/v1.0.0 --dialogue-only
    options of a release for all text: --shift PX, --no-colour, --name NAME (they override the version's entry, as in make_release.py)

Two kinds of zip:
  FE3H-bigger-text-v<version>-<platform>.zip                     one mod for all text (version 1.0.1 on)
  FE3H-dialogue-font-v<version>-<percent>pct-<platform>.zip      the dialogue font mod alone (version 1.0.0)

For every zip it checks that it holds exactly the files of its platform, that its patch holds exactly the words the tools
build for its settings (the dialogue font mod alone: the 27 words of the line pitch fix and two instructions that load the
size of its name; a release for all text: what make_release.RELEASES says the version holds), that its cheat file says the
same as its patch, and that its README names the version and the platform. Then the code is emulated with the program as
each patch leaves it: for a release for all text the four file tests run on the patch file itself (tools/test_pitch_fix.py,
tools/test_ui_scale.py, tools/test_dialogue_shift.py and tools/test_text_colour.py with --ips, so their own checks of the
file apply too); for the dialogue font mod alone the label-draw code is run as tools/test_pitch_fix.py does. Stops at the
first problem."""
import argparse
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)  # -I leaves the script's folder out of the path
import make_patch  # noqa: E402
import make_release  # noqa: E402
import nso_tools  # noqa: E402
import set_bigger_text  # noqa: E402
import set_dialogue_font as sdf  # noqa: E402
import test_pitch_fix as t  # noqa: E402

TITLE_ID = make_patch.TITLE_ID
BUILD_ID, BUILD_ID16 = make_patch.BUILD_ID.upper(), make_patch.BUILD_ID[:16].lower()
IPS, CHEAT = BUILD_ID + ".ips", BUILD_ID16 + ".txt"
SIZE_EDITS = {0x478A30: 8, 0x47AB98: 26}   # address -> the register of the "mov wN, #size" there
NAME = re.compile(r"^FE3H-dialogue-font-v(?P<version>[0-9.]+)-(?P<percent>[0-9]+)pct-(?P<platform>eden|atmosphere)\.zip$")
TEXT_NAME = re.compile(r"^FE3H-bigger-text-v(?P<version>[0-9.]+)-(?P<platform>eden|atmosphere)\.zip$")


def expected_files(size, platform):
    """the files a zip of the dialogue font mod alone holds (the README sits beside what is copied)"""
    if platform == "eden":
        folder = "FE3H-dialogue-font-size%d/" % size
        return [folder + "exefs/" + IPS, folder + "cheats/" + CHEAT, folder + "README.txt"]
    return ["atmosphere/exefs_patches/FE3H-dialogue-font/" + IPS, "atmosphere/contents/%s/cheats/" % TITLE_ID + CHEAT, "README.txt"]


def expected_files_text(folder, platform):
    """the files a zip of the mod for all text holds"""
    if platform == "eden":
        return [folder + "/exefs/" + IPS, folder + "/cheats/" + CHEAT, folder + "/README.txt"]
    return ["atmosphere/exefs_patches/FE3H-bigger-text/" + IPS, "atmosphere/contents/%s/cheats/" % TITLE_ID + CHEAT, "README.txt"]


def ips_words(data):
    """{main address: word} of an IPS file (offsets count from the NSO header, 0x100 bytes before main)"""
    assert data[:5] == b"PATCH" and data[-3:] == b"EOF", "not an IPS file"
    words, p = {}, 5
    while data[p:p + 3] != b"EOF":
        off, n = int.from_bytes(data[p:p + 3], "big"), int.from_bytes(data[p + 3:p + 5], "big")
        p += 5
        assert n == 4 and (off - 0x100) % 4 == 0, "record at IPS offset 0x%x is not one aligned word" % off
        words[off - 0x100] = int.from_bytes(data[p:p + 4], "little")
        p += n
    return words


def size_of(words):
    """the font size a set of words builds, or None"""
    sizes = set((words.get(a, 0) >> 5) & 0xFFFF for a in SIZE_EDITS)
    if len(sizes) != 1 or any(words.get(a, 0) != 0x52800000 | (s << 5) | r for (a, r), s in zip(SIZE_EDITS.items(), sizes)):
        return None
    return sizes.pop()


def cheat_words(data):
    """{main address: word} of a cheat file; its title must fit the limit of the cheat engines"""
    words = {}
    for ln in data.decode("ascii").split("\n"):
        if ln.startswith("["):
            assert len(ln) < 66, "cheat title too long: " + ln
        elif ln:
            op, addr, val = ln.split()
            assert op == "02000000", "%r is not a 4-byte store" % ln
            words[int(addr, 16)] = int(val, 16)
    return words


def machine(image):
    from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    uc.mem_map(t.BASE, (len(image) + 0xFFF) & ~0xFFF)
    uc.mem_write(t.BASE, bytes(image))
    for lo, hi in ((t.STACK, 0x10000), (t.THIS, 0x400), (t.TEXT, 0x20000), (t.CELL, 0x1000)):
        uc.mem_map(lo, hi)
    return uc


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("--dialogue-only", action="store_true", help="the folder holds the dialogue font mod alone (version 1.0.0)")
    ap.add_argument("--dialogue", type=float, default=make_release.DEFAULTS[0], help="the settings the zips for all text were built with")
    ap.add_argument("--menus", type=float, default=make_release.DEFAULTS[1])
    ap.add_argument("--labels", type=float, default=make_release.DEFAULTS[2])
    ap.add_argument("--shift", type=float, help="the zips for all text were built with the dialogue's text this many px further left (default: what make_release.RELEASES says for the version)")
    ap.add_argument("--no-colour", action="store_true", help="the zips for all text were built without the text colours (default: what make_release.RELEASES says for the version)")
    ap.add_argument("--name", help="the mod's folder inside the zips for all text, if the release was built with another name than make_release gives it")
    ap.add_argument("--main", default=os.path.join(ROOT, "extract", "exefs_update", "main"), help="the game program of update 1.2.0")
    a = ap.parse_args()
    zips = sorted(f for f in os.listdir(a.folder) if f.endswith(".zip"))
    assert zips, "no zips in " + a.folder
    flat, _ = nso_tools.flat(open(a.main, "rb").read())
    patches = {}   # the distinct patch files of the folder: {ips bytes: what it is}
    for f in zips:
        m = (NAME if a.dialogue_only else TEXT_NAME).match(f)
        assert m, "unexpected file name " + f
        platform = m.group("platform")
        z = zipfile.ZipFile(os.path.join(a.folder, f))
        bad = z.testzip()
        assert bad is None, "%s: CRC error in %s" % (f, bad)
        if a.dialogue_only:
            size = int(round(sdf.ORIGINAL * (1 + int(m.group("percent")) / 100.0)))
            names = sorted(n for n in z.namelist() if not n.endswith("/"))
            assert names == sorted(expected_files(size, platform)), "%s holds %s" % (f, names)
            readme = z.read([n for n in names if n.endswith("README.txt")][0]).decode("utf-8")
            assert readme.splitlines()[1] == "Version %s: +%s %%, for " % (m.group("version"), m.group("percent")) + {
                "eden": "Eden (Windows, Android) and Peanuts Native (Android)", "atmosphere": "a modded console (Atmosphère)"}[platform], "%s: README title" % f
            data = z.read([n for n in names if n.endswith(IPS)][0])
            words = ips_words(data)
            fix = dict((addr, new) for addr, old, new in sdf.PITCH_FIX)
            assert size_of(words) == size, "%s does not set size %d" % (f, size)
            assert len(words) == len(fix) + len(SIZE_EDITS) and all(words.get(k) == v for k, v in fix.items()), "%s is not PITCH_FIX + the size edits" % f
            assert all(struct.unpack_from("<I", flat, addr)[0] == old for addr, old, new in sdf.PITCH_FIX), "the program does not hold the fix's original words"
            patches.setdefault(data, "dialogue font mod, size %d" % size)
            note = "patch = cheat, words checked"
        else:
            # what the tools build for this version: make_release.RELEASES says what it holds besides the three sizes
            shift, colours, own = make_release.release_profile(m.group("version"), a.shift, (False if a.no_colour else None), a.name)
            colours = set_bigger_text.DEFAULT_COLOURS if colours else None
            settings_name, wanted, counts = set_bigger_text.bigger_text_words(a.dialogue, a.menus, a.labels, shift, colours)
            name = set_bigger_text.check_name(own) if own else settings_name
            heading = make_release.text_heading({"new": bool(shift or counts["colour"]), "shift": shift, "colours": bool(counts["colour"])})
            names = sorted(n for n in z.namelist() if not n.endswith("/"))
            assert names == sorted(expected_files_text(name, platform)), "%s holds %s" % (f, names)
            readme = z.read([n for n in names if n.endswith("README.txt")][0]).decode("utf-8")
            lines = readme.splitlines()
            assert lines[:2] == [heading, make_release.text_title(m.group("version"), platform)], "%s: README title" % f
            data = z.read([n for n in names if n.endswith(IPS)][0])
            words = ips_words(data)
            assert words == dict((addr, new) for addr, old, new, what in wanted), "%s: its patch is not the %d words the tools build for this mod" % (f, len(wanted))
            assert all(struct.unpack_from("<I", flat, addr)[0] == old for addr, old, new, what in wanted), "the program does not hold the original words"
            assert (name in readme and names[0].startswith(name + "/")) if platform == "eden" else "FE3H-bigger-text" in readme, "%s: the mod's name" % f
            patches.setdefault(data, "mod for all text (%s)" % name)
            note = "patch = cheat, %d words = what the tools build, program holds the originals" % len(words)
        assert cheat_words(z.read([n for n in names if n.endswith(CHEAT)][0])) == words, "%s: cheat and patch differ" % f
        print("  %-44s %s" % (f, note))
    assert len(patches) == 1, "the zips hold different patches: %s" % ", ".join(patches.values())
    data, what = next(iter(patches.items()))
    print("  one patch in all zips: %s" % what)

    # the code emulated with the program as the patch leaves it
    f32 = lambda v: struct.unpack("<f", struct.pack("<f", v))[0]
    bits = lambda v: struct.unpack("<I", struct.pack("<f", v))[0]
    words = ips_words(data)
    if a.dialogue_only:
        size = size_of(words)
        orig = machine(flat)
        image = bytearray(flat)
        for addr, word in words.items():
            struct.pack_into("<I", image, addr, word)
        uc = machine(image)
        cases = fails = 0
        for mode in range(16):
            for flag_b in (0, 1):
                for flag_a in (0, 1):
                    cases += 1
                    o, oa = t.run(orig, size, mode, flag_a, flag_b)
                    p, pa = t.run(uc, size, mode, flag_a, flag_b)
                    latin = o[t.S1] == bits(12.0)
                    want = bits(min(f32(12.0), f32(54.0 - f32(f32(size) * f32(1.05))))) if latin and size > sdf.ORIGINAL else o[t.S1]
                    fails += not (p[t.ARRIVED] and p[-1] and p[t.S1] == want and p[t.SPACING] == want and pa[t.TEXT58] == want
                                  and all(x == y for k, (x, y) in enumerate(zip(o, p)) if k not in (t.S1, t.SPACING) + t.SCRATCH))
        print("  size %d: label-draw code emulated with the program as its patch leaves it: %d cases, %d mismatches" % (size, cases, fails))
        assert fails == 0
    else:
        tmp = tempfile.mkdtemp(prefix="fe3h_release_")
        try:
            path = os.path.join(tmp, IPS)
            open(path, "wb").write(data)
            for test, more in (("test_pitch_fix.py", "--all"), ("test_ui_scale.py", "--all"), ("test_dialogue_shift.py", "--all"), ("test_text_colour.py", None)):
                p = subprocess.run([sys.executable, "-I", os.path.join(HERE, test)] + ([more] if more else []) + ["--main", a.main, "--ips", path],
                                   capture_output=True, text=True)
                lines = [ln for ln in (p.stdout + p.stderr).strip().splitlines() if ln.strip()]
                print("  %s on the patch file: %s" % (test, " | ".join(ln.strip() for ln in lines[-3:])))
                assert p.returncode == 0, "%s failed" % test
        finally:
            shutil.rmtree(tmp)
    print("release is fine: %d zips" % len(zips))


if __name__ == "__main__":
    main()
