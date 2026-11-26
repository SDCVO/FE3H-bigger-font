"""Scratch: prove that the --ips modes of the two emulation tests reject a patch file with a wrong word.

    py -I _mutation_check.py IPS FILE   (FILE: any built patch file to test as well, optional)

Writes mutated copies of the IPS file into a temporary folder, runs test_pitch_fix.py and test_ui_scale.py on each and
prints the exit code and the last line of each run. A mutation marked "rejected" must make at least one test exit with 1
and print why; one marked "consistent" is another valid mod and must pass both."""
import os
import shutil
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I leaves the script's folder out of the path
import set_dialogue_font as sdf  # noqa: E402
import set_ui_scale as sus  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


def ips_of(words):
    out = b"PATCH"
    for a, w in sorted(words.items()):
        out += struct.pack(">I", a + 0x100)[1:] + struct.pack(">H", 4) + struct.pack("<I", w)  # offset (3 bytes), length, data
    return out + b"EOF"


def main():
    src = sys.argv[1]
    words = sus.ips_words(open(src, "rb").read())
    assert len(words) == 34 and words[sdf.PITCH_WORD] == sdf.pitch_word(48.0), "expected the combined mod's file"

    def drop_all(addresses):  # the file's words without those at these addresses
        gone = set(addresses)
        return dict((x, w) for x, w in words.items() if x not in gone)

    def with_(changed, gone=()):  # the file's words with some replaced (or dropped)
        out = drop_all(gone)
        out.update(changed)
        return out

    mutations = [  # (name, the changed words, "rejected" or "consistent")
        ("the pitch constant on one path only 48 -> 54", with_({sdf.PITCH_WORD: sdf.pitch_word(54.0)}), "rejected"),
        ("one pitch-fix word changed (the min)", with_({0x5EE3FC: 0x1E255820}), "rejected"),
        ("one pitch-fix word missing", drop_all((0x5EE400,)), "rejected"),
        ("the dialogue size on one path only 46 -> 52", with_({sdf.SIZE_WORDS[1][0]: sdf.size_word(26, 52)}), "rejected"),
        ("one of the two scale words at another factor", with_({sus.CODE_ORIGINAL[0][0]: sus.fmov_word(1, sus.fmov_imm8(1.0625))}), "rejected"),
        ("one of the two scale words missing", drop_all((sus.CODE_ORIGINAL[0][0],)), "rejected"),
        ("a layout-text word changed", with_({sus.LAYOUT_ORIGINAL[1][0]: sus.FMUL_S8_S8_S9 ^ (8 << 5)}), "rejected"),
        ("a layout-text word missing", drop_all((sus.LAYOUT_ORIGINAL[2][0],)), "rejected"),
        ("both scale words at x1.0625, the pitch constant left at 48", with_({sus.CODE_ORIGINAL[0][0]: sus.fmov_word(1, sus.fmov_imm8(1.0625)),
                                                                          sus.CODE_ORIGINAL[1][0]: sus.fmov_word(0, sus.fmov_imm8(1.0625))}), "rejected"),
        ("both scale words at x1.0625 with the matching pitch constant", with_({sus.CODE_ORIGINAL[0][0]: sus.fmov_word(1, sus.fmov_imm8(1.0625)),
                                                                               sus.CODE_ORIGINAL[1][0]: sus.fmov_word(0, sus.fmov_imm8(1.0625)),
                                                                               0x5EE3A0: sdf.pitch_word(sdf.PITCH / 1.0625),
                                                                               sdf.PITCH_WORD: sdf.pitch_word(sdf.PITCH / 1.0625)}), "consistent"),
        ("the dialogue at size 44 on both paths", with_({sdf.SIZE_WORDS[0][0]: sdf.size_word(8, 44), sdf.SIZE_WORDS[1][0]: sdf.size_word(26, 44)}), "consistent"),
        ("the dialogue at size 44 on both paths, the pitch fix left out (not what the tools build)", with_({sdf.SIZE_WORDS[0][0]: sdf.size_word(8, 44), sdf.SIZE_WORDS[1][0]: sdf.size_word(26, 44)},
                                                                                                      gone=[a for a, o, n in sdf.PITCH_FIX]), "rejected"),
        ("the dialogue at size 30 on both paths, no pitch fix needed", with_({sdf.SIZE_WORDS[0][0]: sdf.size_word(8, 30), sdf.SIZE_WORDS[1][0]: sdf.size_word(26, 30)},
                                                                            gone=[a for a, o, n in sdf.PITCH_FIX]), "consistent"),
    ]
    tests = ("test_pitch_fix.py", "test_ui_scale.py")
    tmp = tempfile.mkdtemp(prefix="fe3h_mutation_")
    bad = 0
    try:
        runs = [("the file itself", src, "consistent")] + [(name, os.path.join(tmp, "m%d.ips" % i), kind) for i, (name, _, kind) in enumerate(mutations)]
        for i, (name, _, kind) in enumerate(mutations):
            open(os.path.join(tmp, "m%d.ips" % i), "wb").write(ips_of(mutations[i][1]))
        for name, path, kind in runs:
            codes, last = [], []
            for t in tests:
                p = subprocess.run([sys.executable, "-I", os.path.join(HERE, t), "--all", "--ips", path], capture_output=True, text=True)
                codes.append(p.returncode)
                line = ((p.stdout + p.stderr).strip().splitlines() or [""])[-1]  # the test's last line: its verdict, or why it refused the file
                last.append(line.replace(tmp + os.sep, ""))
            rejected = any(c != 0 for c in codes)
            ok = rejected if kind == "rejected" else not rejected
            bad += not ok
            print("%s  %-46s %s | %s | %s" % ("ok  " if ok else "FAIL", name, codes, last[0], last[1]))
    finally:
        shutil.rmtree(tmp)
    print("%d mutations, %d unexpected outcomes" % (len(mutations), bad))
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
