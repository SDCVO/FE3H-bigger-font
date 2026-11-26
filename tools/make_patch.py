"""Build code patches for Fire Emblem: Three Houses, update 1.2.0 (program build id 89048449ba238c8cf565518b83bf02d3), from
a list of instruction edits, in the forms the emulators and a modded console read, after showing the original words.

    py -I make_patch.py --main extract/exefs_update/main --out dist/<name> --title "<title>" --force EDIT [EDIT ...]
    EDIT = main+0xADDR:NEWWORD:what it does        (NEWWORD: 8 hex digits, the replacement 32-bit instruction word)
    EDIT = main+0xADDR:NEWWORD:OLDWORD:what it does (OLDWORD: the word that must be there first; the build stops otherwise)
    option --show LO:HI prints the patched disassembly of main+LO..main+HI after the edits

Written under --out:
    mod/exefs/<BUILD ID>.ips        IPS patch. Offsets count from the start of the decompressed module file, which begins
                                    with a 0x100-byte header, so IPS offset = main + 0x100.
    mod/cheats/<build id>.txt       Atmosphere cheat: stores the words at main+ADDR (code pages can be written by cheats).
                                    Named with the first 8 bytes of the build id, as Atmosphere, Peanuts and Eden 0.2 expect.
    README.txt
`mod` is the folder to copy into  Eden: %APPDATA%\\eden\\load\\010055D009F78000\\   (Eden 0.2 reads <mod>\\exefs and <mod>\\cheats;
the build id in the file name must be upper case).  Atmosphere reads IPS patches only from
atmosphere\\exefs_patches\\<any folder>\\ and cheats from atmosphere\\contents\\<title id>\\cheats\\, so there the two files go
to those two places; an IPS file in atmosphere\\contents\\<title id>\\exefs\\ is ignored (tools/make_release.py packs this)."""
import argparse
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I leaves the script's folder out of the path
import nso_tools  # noqa: E402

TITLE_ID = "010055D009F78000"
BUILD_ID = "89048449ba238c8cf565518b83bf02d3"
NSO_HEADER = 0x100


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--main", required=True, help="the NSO file of the update's main, as extracted from the update")
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", required=True, help="cheat title (under 64 characters) and readme heading")
    ap.add_argument("--force", action="store_true", help="replace an existing output folder")
    ap.add_argument("--show", help="LO:HI in main+0x... form: print the patched disassembly of that range")
    ap.add_argument("edits", nargs="+")
    a = ap.parse_args()
    out_root = os.path.join(a.out, "mod")
    if os.path.isdir(out_root) and os.listdir(out_root) and not a.force:
        raise SystemExit("%s exists and is not empty (use --force to replace it)" % out_root)
    d = open(a.main, "rb").read()
    flat, _ = nso_tools.flat(d)
    if d[0x40:0x50].hex() != BUILD_ID:
        raise SystemExit("this is not the expected build: module id %s" % d[0x40:0x50].hex())
    if len(a.title) >= 64:
        raise SystemExit("the cheat title must stay under 64 characters")
    edits = []
    for e in a.edits:
        parts = e.split(":", 3)  # address : new word : [old word :] description (the description may contain colons)
        if len(parts) < 3:
            raise SystemExit("bad edit %r" % e)
        addr = int(parts[0].replace("main+", ""), 0)
        new = int(parts[1], 16)
        has_old = re.match(r"^[0-9a-fA-F]{8}$", parts[2]) is not None
        old = int(parts[2], 16) if has_old else None
        comment = parts[3] if has_old else ":".join(parts[2:])
        if addr % 4 or not 0 <= addr < len(flat) - 4:
            raise SystemExit("bad address in %r" % e)
        cur = struct.unpack_from("<I", flat, addr)[0]
        if old is not None and cur != old:
            raise SystemExit("main+0x%x holds %08x, expected %08x: not the build these edits were made for" % (addr, cur, old))
        if cur == new:
            raise SystemExit("main+0x%x already holds %08x" % (addr, new))
        edits.append((addr, cur, new, comment))
    for addr, cur, new, comment in edits:
        print("main+0x%-8x %08x -> %08x  %s" % (addr, cur, new, comment))
    if a.show:
        import capstone
        patched = bytearray(flat)
        for addr, cur, new, comment in edits:
            struct.pack_into("<I", patched, addr, new)
        lo_s, hi_s = a.show.split(":")
        lo, hi = (int(x.replace("main+", ""), 0) for x in (lo_s, hi_s))
        md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
        print("patched disassembly:")
        for y in md.disasm(bytes(patched[lo:hi]), lo):
            print("  main+0x%-7x %s %s" % (y.address, y.mnemonic, y.op_str))

    def write(rel, data):
        p = os.path.join(a.out, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)
        print("wrote", p)

    bid = BUILD_ID.upper()
    ips = bytearray(b"PATCH")
    for addr, cur, new, comment in edits:
        off = addr + NSO_HEADER
        if off + 4 >= 1 << 24:
            raise SystemExit("offset too large for IPS")
        ips += struct.pack(">I", off)[1:] + struct.pack(">H", 4) + struct.pack("<I", new)
    ips += b"EOF"
    write(os.path.join("mod", "exefs", bid + ".ips"), bytes(ips))

    # Atmosphere cheat: there is no comment syntax, only the [title] and the opcodes.
    # 0TMR00AA AAAAAAAA VVVVVVVV: store T bytes of V at base(M) + A + reg[R]; T = 2 means 4 bytes, M = 0 is the main module.
    lines = ["[%s]" % a.title]
    for addr, cur, new, comment in edits:
        lines.append("02000000 %08X %08X" % (addr, new))
    write(os.path.join("mod", "cheats", BUILD_ID[:16] + ".txt"), ("\n".join(lines) + "\n").encode("ascii"))

    read = [a.title, "",
            "Game: Fire Emblem: Three Houses, title %s, update 1.2.0 only (program build id %s)." % (TITLE_ID, BUILD_ID),
            "On another version the patched words would fall on different instructions.", "",
            "Eden 0.2: copy the folder `mod` into %%APPDATA%%\\eden\\load\\%s\\ (so that a folder with `exefs` and" % TITLE_ID,
            "  `cheats` inside sits there). The mod can be switched off in the game's add-ons window.",
            "Modded console (Atmosphere): the IPS file goes into atmosphere\\exefs_patches\\<any folder>\\ and the cheat",
            "  file into atmosphere\\contents\\%s\\cheats\\ . Atmosphere ignores IPS files in contents\\<title id>\\exefs\\." % TITLE_ID,
            "Peanuts: add the folder as a mod under Mods & Cheats (Build with mods); a cheat that writes code is not safe there.", "",
            "Edits (addresses are main+0x...):"]
    for addr, cur, new, comment in edits:
        read.append("  main+0x%-8x %08x -> %08x  %s" % (addr, cur, new, comment))
    write("README.txt", ("\n".join(read) + "\n").encode("utf-8"))


if __name__ == "__main__":
    main()
