"""The update's index files (patch4/INFO0.bin, INFO1.bin): which archive entry number each patch file overrides.

    py -I kt_info.py DIR [--grep REGEX] [--stats]

INFO0.bin: 0x120-byte entries {u64 entry number, u64 size, u64 stored size, u64 compressed, char path[0x100]}; INFO1.bin: 0x118-byte entries
{u64 entry number, u64, u64, char path[0x100]}, a placeholder name where the patch has no file; INFO2.bin: the two entry counts.
"""
import argparse
import os
import re
import struct
import sys


def read(path):
    d = open(path, "rb").read()
    if b"rom:/pat" not in d[:0x40]:
        raise SystemExit("%s: not the index form read here" % path)
    return d


def entries(d, size):
    out = []
    for p in range(0, len(d) - size + 1, size):
        a, b, c = struct.unpack_from("<QQQ", d, p)
        path = d[p + (0x20 if size == 0x120 else 0x18):p + size].split(b"\0")[0].decode("ascii", "replace")
        out.append((a, b, c, path))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir")
    ap.add_argument("--grep")
    ap.add_argument("--stats", action="store_true")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    info0 = entries(read(os.path.join(args.dir, "INFO0.bin")), 0x120)
    info1 = entries(read(os.path.join(args.dir, "INFO1.bin")), 0x118)
    counts = struct.unpack("<QQ", open(os.path.join(args.dir, "INFO2.bin"), "rb").read(16))
    print("INFO0: %d entries (INFO2 says %d); INFO1: %d entries (INFO2 says %d)" % (len(info0), counts[0], len(info1), counts[1]))
    numbered = [e for e in info0 if e[0] < 0x10000]
    print("INFO0: entry numbers %d..%d, %d of them below 0x10000" % (min(e[0] for e in numbered), max(e[0] for e in numbered), len(numbered)))
    real1 = [e for e in info1 if "not_exists" not in e[3]]
    print("INFO1: %d entries name a real file; entry numbers %d..%d" % (len(real1), min(e[0] for e in real1), max(e[0] for e in real1)))
    if args.stats:
        import collections
        for name, es in (("INFO0", info0), ("INFO1", real1)):
            c = collections.Counter("/".join(e[3].split("/")[2:4]) for e in es)
            print("%s by folder:" % name)
            for k, v in sorted(c.items()):
                print("   %5d  %s" % (v, k))
    rx = re.compile(args.grep, re.I) if args.grep else None
    if rx:
        for name, es in (("INFO0", info0), ("INFO1", real1)):
            for a, b, c, path in es:
                if rx.search(path):
                    print("%s  entry %5d  size %10d  stored %10d  %s" % (name, a, b, c, path))


if __name__ == "__main__":
    main()
