"""NintendoWare layout archives of Fire Emblem: Three Houses (SARC archives holding BFLYT layouts) in the game's LINKDATA. kt_link.py opens the archive.

The files here are little-endian and differ a little from the published description; every layout below was read off the bytes.

    py -I nw_layout.py --keys prod.keys --nsp "Game.nsp" sarc ENTRY [ENTRY ...]
    py -I nw_layout.py --keys prod.keys --nsp "Game.nsp" layouts [--boxes] [--grep REGEX] ENTRY [ENTRY ...]
    py -I nw_layout.py --keys prod.keys --nsp "Game.nsp" extract ENTRY --out DIR
    py -I nw_layout.py --keys prod.keys --nsp "Game.nsp" dump ENTRY NAME

"sarc" lists an archive's members; "layouts" reads every BFLYT in the archives (canvas, fonts, panes, and with --boxes every text pane with
its font size); "extract" writes the members of one archive; "dump" prints a layout's sections.
"""
import argparse
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I leaves the script's folder out of the path
import kt_link  # noqa: E402


def sarc(d):
    """[(name, offset, size)] of a SARC archive's members, by ascending offset.

    'SARC', u16 header size (0x14), u16 byte mark (0xFEFF), u32 file size, u16 where the data starts, u16 0, u32 version (0x100); an SFAT node
    ('SFAT', u16 0xC, u16 entry count, u32 hash key) with 16-byte entries {u32 hash, u32 name, u32 data offset from the data start, u32 size}: the
    name has bit 24 set when there is one and its low 24 bits are the offset into the name strings in 4-byte units; an SFNT node ('SFNT', u16 8,
    u16 0) whose name strings follow its 8 bytes.
    """
    if d[:4] != b"SARC":
        raise SystemExit("not a SARC (magic %r)" % d[:4])
    hsize, mark, _, start = struct.unpack_from("<HHIH", d, 4)
    if mark != 0xFEFF:
        raise SystemExit("SARC byte mark 0x%04x: not the little-endian form read here" % mark)
    p = hsize
    if d[p:p + 4] != b"SFAT":
        raise SystemExit("no SFAT node at 0x%x" % p)
    n = struct.unpack_from("<H", d, p + 6)[0]
    q = p + 0xC + 16 * n
    if d[q:q + 4] != b"SFNT":
        raise SystemExit("no SFNT node at 0x%x (after %d 16-byte entries)" % (q, n))
    out = []
    for i in range(n):
        hsh, name, off, size = struct.unpack_from("<IIII", d, p + 0xC + 16 * i)
        if name >> 24:
            so = q + 8 + (name & 0xFFFFFF) * 4
            nm = d[so:d.index(b"\0", so)].decode("ascii", "replace")
        else:
            nm = "(hash %08x)" % hsh
        if start + off + size > len(d):  # the last entry's size field is not one: the member runs to the end of the archive
            size = len(d) - start - off
        out.append((nm, start + off, size))
    return sorted(out, key=lambda t: t[1])


PANE_TYPES = {b"pan1": "pane", b"pic1": "picture", b"txt1": "text", b"bnd1": "bounding", b"wnd1": "window", b"prt1": "parts"}


def sections(d, off, size):
    """[(tag, the section's offset in d, its size)] of a layout or animation: an 8-byte header {tag, u32 size} then its data, one after the other.

    The file header is 'FLYT' (or 'FLAN'), u16 byte mark (0xFEFF), u16 header size (0x14), u32 version, u32 file size, u16 section count, u16 0.
    Offsets inside a section count from the section's start.
    """
    if d[off:off + 4] not in (b"FLYT", b"FLAN"):
        raise SystemExit("not a layout or animation (magic %r)" % d[off:off + 4])
    if struct.unpack_from("<H", d, off + 4)[0] != 0xFEFF:
        raise SystemExit("%s byte mark is not 0xFEFF (little-endian)" % d[off:off + 4].decode())
    hsize = struct.unpack_from("<H", d, off + 6)[0]
    nsec = struct.unpack_from("<H", d, off + 0x10)[0]
    out, p = [], off + hsize
    for _ in range(nsec):
        if p + 8 > off + size:
            raise SystemExit("a section header lies past the end of the file")
        s = struct.unpack_from("<I", d, p + 4)[0]
        out.append((d[p:p + 4], p, s))
        p += s
    return out


def zstr(d, o):
    return d[o:d.index(b"\0", o)].decode("ascii", "replace") if 0 <= o < len(d) else ""


def pane_name(d, so):
    """A pane section's name: flags, origin, alpha and a pad byte follow its 8-byte header, then the name itself (NUL-terminated)."""
    return zstr(d, so + 0xC)


def layout(d, off, size):
    """One layout: its canvas, its fonts, its sections and its panes (type, name, the pane they are in).

    fnl1 holds u32 count, a u32 offset to the names (from that field's own position) and the names one after the other.
    """
    secs = sections(d, off, size)
    lyt1 = next((s for s in secs if s[0] == b"lyt1"), None)
    canvas = struct.unpack_from("<B3xff", d, lyt1[1] + 8) if lyt1 else (0, 0.0, 0.0)  # centred, width, height
    fonts = []
    fnl1 = next((s for s in secs if s[0] == b"fnl1"), None)
    if fnl1:
        so = fnl1[1]
        cnt = struct.unpack_from("<I", d, so + 8)[0]
        p = so + 0xC + struct.unpack_from("<I", d, so + 0xC)[0]
        for _ in range(cnt):
            fonts.append(zstr(d, p))
            p += len(fonts[-1]) + 1
            while p < so + fnl1[2] and d[p] == 0:
                p += 1
    panes, stack = [], []
    for tag, so, ssz in secs:
        if tag in PANE_TYPES:
            name = pane_name(d, so)
            panes.append({"type": PANE_TYPES[tag], "name": name, "in": stack[-1] if stack else None, "off": so, "size": ssz})
            if tag == b"pan1" and d[so + 8] & 1:
                stack.append(name)
        elif tag == b"grp1":
            stack = []
            panes.append({"type": "group", "name": pane_name(d, so), "in": None, "off": so, "size": ssz})
    return {"canvas": canvas, "fonts": fonts, "panes": panes, "sections": secs}


def text_boxes(d, off, size):
    """The layout's text panes, one per txt1 section, as this game's files have them (and as the FE3H modding wiki names the fields):

    the name at +0xC; u32 0 at +0x28; the pane's f32 translate x, y, z at +0x2C, rotate at +0x38, f32 scale x, y at +0x44, f32 size w, h at
    +0x4C; u16 text capacity x, y at +0x54; u32 a running number of the pane at +0x58; u32 text flags at +0x5C; where the low byte at +0x24 points
    (0x70 in every one seen; the next byte is 0 except in a few panes such as cnv_choice_win's c_text_00, which hold 0x63 there): f32
    FontXYSize, the font size across and down; the text (UTF-16, NUL-terminated) some way after it.
    -> [(name, font size x, font size y, pane x, pane y, pane w, pane h, capacity x, characters of text)]
    """
    out = []
    for tag, so, ssz in sections(d, off, size):
        if tag != b"txt1":
            continue
        capx, capy = struct.unpack_from("<HH", d, so + 0x54)
        x, y, _, _, _, _, w, h = struct.unpack_from("<8f", d, so + 0x2C)
        data = so + d[so + 0x24]
        fsx, fsy = struct.unpack_from("<2f", d, data)
        rest = d[data + 0x2C:so + ssz]
        t = next((k for k in range(0, len(rest) - 1, 2) if rest[k:k + 2] != b"\0\0"), len(rest))
        n = next((k for k in range(t, len(rest) - 1, 2) if rest[k:k + 2] == b"\0\0"), len(rest)) // 2
        out.append((pane_name(d, so), fsx, fsy, x, y, w, h, capx, n - t // 2))
    return out


def cmd_sarc(link, args):
    for i in args.entries:
        d, why = link.data(i)
        if d is None:
            print("entry %d: %s" % (i, why))
            continue
        print("== entry %d (%d bytes)" % (i, len(d)))
        for name, off, size in sarc(d):
            print("   0x%06x %-52s %9d  %s" % (off, name, size, d[off:off + 4].decode("ascii", "replace")))


def cmd_layouts(link, args):
    rx = re.compile(args.grep.encode("ascii"), re.I) if args.grep else None
    sizes, fonts = {}, {}
    for i in args.entries:
        d, why = link.data(i)
        if d is None:
            print("entry %d: %s" % (i, why))
            continue
        for name, off, size in sarc(d):
            if d[off:off + 4] != b"FLYT":
                continue
            L = layout(d, off, size)
            c = L["canvas"]
            boxes = text_boxes(d, off, size)
            print("entry %d  %-44s canvas %.0fx%.0f  fonts %s  panes %d  text panes %d" % (
                i, name, c[1], c[2], L["fonts"], sum(1 for p in L["panes"] if p["type"] != "group"), len(boxes)))
            for f in L["fonts"]:
                fonts[f] = fonts.get(f, 0) + 1
            for nm, fsx, fsy, x, y, w, h, capx, n in boxes:
                sizes[fsx] = sizes.get(fsx, 0) + 1
                if args.boxes and (rx is None or rx.search(name) or rx.search(nm)):
                    print("      text pane %-30s size %gx%g  pane at (%.0f, %.0f) %.0fx%.0f  capacity %d  %d chars" % (nm, fsx, fsy, x, y, w, h, capx, n))
    print("font sizes over all text panes: %s" % ", ".join("%g x%d" % kv for kv in sorted(sizes.items())))
    print("fonts over all layouts: %s" % ", ".join("%s x%d" % kv for kv in sorted(fonts.items())))


def cmd_extract(link, args):
    d, why = link.data(args.entry)
    if d is None:
        raise SystemExit(why)
    os.makedirs(args.out, exist_ok=True)
    for name, off, size in sarc(d):
        with open(os.path.join(args.out, name.replace("/", "_")), "wb") as fo:
            fo.write(d[off:off + size])
        print("%-48s %9d" % (name, size))


def cmd_dump(link, args):
    d, why = link.data(args.entry)
    if d is None:
        raise SystemExit(why)
    m = next((m for m in sarc(d) if m[0] == args.name), None)
    if m is None:
        raise SystemExit("no member named %s" % args.name)
    _, off, size = m
    for tag, so, ssz in sections(d, off, size):
        print("   %s at 0x%06x, %d bytes  %s" % (tag.decode("ascii", "replace"), so, ssz, pane_name(d, so) if tag in PANE_TYPES else ""))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keys", required=True, help="prod.keys")
    ap.add_argument("--nsp", required=True, help="the .nsp to read")
    ap.add_argument("command", choices=["sarc", "layouts", "extract", "dump"])
    ap.add_argument("rest", nargs="*")
    ap.add_argument("--out")
    ap.add_argument("--boxes", action="store_true", help="layouts: list every text pane")
    ap.add_argument("--grep", help="layouts: only layouts or text panes whose name matches")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    link = kt_link.Link(args)
    if args.command == "sarc":
        args.entries = [int(x) for x in args.rest]
        cmd_sarc(link, args)
    elif args.command == "layouts":
        args.entries = [int(x) for x in args.rest]
        cmd_layouts(link, args)
    elif args.command == "extract":
        args.entry = int(args.rest[0])
        cmd_extract(link, args)
    else:
        args.entry, args.name = int(args.rest[0]), args.rest[1]
        cmd_dump(link, args)


if __name__ == "__main__":
    main()
