"""Check a release built by make_release.py: a folder of zips, one per size and platform.

    py -I check_release.py releases/v1.0.0 [--main extract/exefs_update/main]

For every zip FE3H-dialogue-font-v<version>-<percent>pct-<platform>.zip it checks that it holds exactly the files of
its platform, that its patch holds the 27 words of the line pitch fix and two instructions that load the size of its
name, that its cheat file says the same as its patch, and that its README names the size and the platform. Then,
once per size, the label-draw code is emulated (as tools/test_pitch_fix.py does) with the program as the patch leaves
it. Stops at the first problem."""
import argparse
import os
import re
import struct
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)  # -I leaves the script's folder out of the path
import nso_tools  # noqa: E402
import set_dialogue_font as sdf  # noqa: E402
import test_pitch_fix as t  # noqa: E402

TITLE_ID = "010055D009F78000"
BUILD_ID, BUILD_ID16 = "89048449BA238C8CF565518B83BF02D3", "89048449ba238c8c"
IPS, CHEAT = BUILD_ID + ".ips", BUILD_ID16 + ".txt"
SIZE_EDITS = {0x478A30: 8, 0x47AB98: 26}   # address -> the register of the "mov wN, #size" there
NAME = re.compile(r"^FE3H-dialogue-font-v(?P<version>[0-9.]+)-(?P<percent>[0-9]+)pct-(?P<platform>eden|atmosphere)\.zip$")


def expected_files(size, platform):
    """the files a zip of that size and platform holds (the README sits beside what is copied)"""
    if platform == "eden":
        folder = "FE3H-dialogue-font-size%d/" % size
        return [folder + "exefs/" + IPS, folder + "cheats/" + CHEAT, folder + "README.txt"]
    return ["atmosphere/exefs_patches/FE3H-dialogue-font/" + IPS, "atmosphere/contents/%s/cheats/" % TITLE_ID + CHEAT, "README.txt"]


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
    ap.add_argument("--main", default=os.path.join(ROOT, "extract", "exefs_update", "main"), help="the game program of update 1.2.0")
    a = ap.parse_args()
    zips = sorted(f for f in os.listdir(a.folder) if f.endswith(".zip"))
    assert zips, "no zips in " + a.folder
    fix = dict((addr, new) for addr, old, new in sdf.PITCH_FIX)
    words_of = {}   # size -> the words of its patch
    for f in zips:
        m = NAME.match(f)
        assert m, "unexpected file name " + f
        size, platform = int(round(sdf.ORIGINAL * (1 + int(m.group("percent")) / 100.0))), m.group("platform")
        z = zipfile.ZipFile(os.path.join(a.folder, f))
        bad = z.testzip()
        assert bad is None, "%s: CRC error in %s" % (f, bad)
        names = sorted(n for n in z.namelist() if not n.endswith("/"))
        assert names == sorted(expected_files(size, platform)), "%s holds %s" % (f, names)
        readme = z.read([n for n in names if n.endswith("README.txt")][0]).decode("utf-8")
        assert readme.splitlines()[1] == "Version %s: +%s %%, for " % (m.group("version"), m.group("percent")) + {
            "eden": "Eden (Windows, Android) and Peanuts Native (Android)", "atmosphere": "a modded console (Atmosphère)"}[platform], "%s: README title" % f
        words = ips_words(z.read([n for n in names if n.endswith(IPS)][0]))
        assert size_of(words) == size, "%s does not set size %d" % (f, size)
        assert len(words) == len(fix) + len(SIZE_EDITS) and all(words.get(k) == v for k, v in fix.items()), "%s is not PITCH_FIX + the size edits" % f
        assert words_of.setdefault(size, words) == words, "size %d: patches differ" % size
        cheat = {}
        for ln in z.read([n for n in names if n.endswith(CHEAT)][0]).decode("ascii").split("\n"):
            if ln.startswith("["):
                assert len(ln) < 66, "%s: cheat title too long" % f
            elif ln:
                op, addr, val = ln.split()
                assert op == "02000000", "%s: %r is not a 4-byte store" % (f, ln)
                cheat[int(addr, 16)] = int(val, 16)
        assert cheat == words, "%s: cheat and patch differ" % f
        print("  %-52s %s" % (f, "patch = cheat, words checked"))
    flat, _ = nso_tools.flat(open(a.main, "rb").read())
    f32 = lambda v: struct.unpack("<f", struct.pack("<f", v))[0]
    bits = lambda v: struct.unpack("<I", struct.pack("<f", v))[0]
    orig = machine(flat)
    for size in sorted(words_of):
        image = bytearray(flat)
        for addr, word in words_of[size].items():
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
    print("release is fine: %d zips" % len(zips))


if __name__ == "__main__":
    main()
