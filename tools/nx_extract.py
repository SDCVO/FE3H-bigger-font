"""Read-only reader for an encrypted Nintendo Switch NSP: NCA headers, ExeFS and RomFS (listing and extraction), with an update's patch
file system read over the base game's.

The keys are the owner's own prod.keys / title.keys. Formats and the CTR / XTS counter conventions follow the public switchbrew NCA and NSP
documentation as implemented in peanuts-native's dm/peanuts/import/nx_nca.c, which was consulted for this (also for the patch sections).
The NSP and the key files are only read; key values are never printed.

    py -I nx_extract.py --keys prod.keys --nsp "Game.nsp" info
    py -I nx_extract.py --keys prod.keys --nsp "Game.nsp" romfs [--grep REGEX] [--out listing.txt]
    py -I nx_extract.py --keys prod.keys --nsp "Game.nsp" exefs [NAME --out FILE]
    py -I nx_extract.py --keys prod.keys --nsp "Game.nsp" extract PATH [--out DIR]
    py -I nx_extract.py --keys prod.keys --nsp "Game-update.nsp" --base "Game.nsp" romfs|extract ...

With --base, an update's patch file system (a BKTR section) is read as the game sees it: its own files over the base game's.
"""
import argparse
import bisect
import os
import re
import struct
import sys

import lz4.block
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

CHUNK = 8 << 20
CONTENT_TYPES = {0: "program", 1: "meta", 2: "control", 3: "manual", 4: "data", 5: "publicdata"}
HEX = re.compile(r"^[0-9a-fA-F]+$")


def u32(b, o=0):
    return struct.unpack_from("<I", b, o)[0]


def u64(b, o=0):
    return struct.unpack_from("<Q", b, o)[0]


def cstr(buf, off):
    return buf[off:buf.index(b"\0", off)].decode("ascii", "replace")


def xor(a, b):
    return bytes(x ^ y for x, y in zip(a, b))


def gf_mul2(t):
    """The tweak times x in GF(2^128), IEEE 1619 bit order (the carry leaves the top bit of the last byte and returns as 0x87)."""
    out = bytearray(16)
    carry = 0
    for i in range(16):
        out[i] = ((t[i] << 1) & 0xFF) | carry
        carry = t[i] >> 7
    if carry:
        out[0] ^= 0x87
    return bytes(out)


class Aes:
    def __init__(self, key):
        self.key = key

    def _run(self, mode, data, op):
        c = getattr(Cipher(algorithms.AES(self.key), mode), op)()
        return c.update(data) + c.finalize()

    def ecb_encrypt(self, data):
        return self._run(modes.ECB(), data, "encryptor")

    def ecb_decrypt(self, data):
        return self._run(modes.ECB(), data, "decryptor")

    def ctr(self, block, data):
        """AES-CTR with `block` as the counter of data's first 16-byte block (a 128-bit big-endian counter)."""
        return self._run(modes.CTR(block), data, "encryptor")


def xts_decrypt(header_key, sector, data):
    """Nintendo's AES-XTS over 0x200-byte sectors: the sector number as a big-endian tweak (data key = first half, tweak key = second half)."""
    a1, a2 = Aes(header_key[:16]), Aes(header_key[16:])
    out = bytearray()
    for off in range(0, len(data), 0x200):
        chunk = data[off:off + 0x200]
        t = a2.ecb_encrypt((sector + off // 0x200).to_bytes(16, "big"))
        tweaks = []
        mixed = bytearray()
        for i in range(0, len(chunk), 16):
            tweaks.append(t)
            mixed += xor(chunk[i:i + 16], t)
            t = gf_mul2(t)
        plain = a1.ecb_decrypt(bytes(mixed))
        for i in range(0, len(chunk), 16):
            out += xor(plain[i:i + 16], tweaks[i // 16])
    return bytes(out)


def load_keys(path):
    """name -> bytes of a key file ("name = hex" lines; '#' or ';' start a comment)."""
    keys = {}
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = re.split(r"[#;]", line, 1)[0].strip()
            if "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip()
            if v[:2].lower() == "0x":
                v = v[2:]
            if HEX.match(v) and len(v) % 2 == 0:
                keys[k] = bytes.fromhex(v)
    return keys


def load_tickets(f, entries):
    """The NSP's common tickets: rights id -> the ticket's (still wrapped) title key."""
    out = {}
    for e in entries:
        if not e["name"].endswith(".tik") or e["size"] < 0x2C0 or e["size"] > 0x4000:
            continue
        f.seek(e["off"])
        t = f.read(e["size"])
        body = {0x10000: 0x240, 0x10004: 0x140, 0x10005: 0x80, 0x10001: 0x140, 0x10002: 0x80, 0x10003: 0x60}.get(u32(t), 0x140)
        if body + 0x170 <= len(t) and t[body + 0x141] == 0:  # a common ticket
            out[t[body + 0x160:body + 0x170]] = ("ticket " + e["name"], t[body + 0x40:body + 0x50])
    return out


def read_pfs0(f):
    """The NSP's entries (a PFS0 container)."""
    f.seek(0)
    h = f.read(0x10)
    if h[:4] != b"PFS0":
        raise SystemExit("not a PFS0 container (magic %r)" % h[:4])
    nf, sts = u32(h, 4), u32(h, 8)
    ents, names = f.read(0x18 * nf), f.read(sts)
    base = 0x10 + 0x18 * nf + sts
    out = []
    for i in range(nf):
        off, size, noff = struct.unpack_from("<QQI", ents, i * 0x18)
        out.append({"off": base + off, "size": size, "name": cstr(names, noff)})
    return out


class Section:
    def __init__(self, hdr, i):
        te, fh = hdr[0x240 + 0x10 * i:0x250 + 0x10 * i], hdr[0x400 + 0x200 * i:0x600 + 0x200 * i]
        self.start, self.end = u32(te), u32(te, 4)  # in 0x200-byte media units
        self.present = self.end != 0
        self.fs_type, self.crypt = fh[2], fh[4]  # 0 RomFS, 1 PFS0; crypt 1 none, 3 CTR, 4 BKTR (a patch over the base game's section)
        self.fh = fh
        self.ctr = fh[0x140:0x148][::-1] + b"\0" * 8  # the section's counter template: bytes 0..8, 8..16 come from the offset
        self.data_off = u64(fh, 0x40) if self.fs_type == 1 else u64(fh, 0x8 + 0x10 + 0x18 * 5)  # the PFS0, or RomFS level 6
        self.sparse = any(fh[0x148:0x178])
        self.compressed = any(fh[0x178:0x1A0])
        self.reloc = self.subs = None

    def __repr__(self):
        return "section at 0x%x, %d bytes, fs type %d, crypto %d" % (self.start * 0x200, (self.end - self.start) * 0x200, self.fs_type, self.crypt)


class Nca:
    def __init__(self, f, e, keys, tickets):
        self.f, self.name, self.off, self.size = f, e["name"], e["off"], e["size"]
        self.base = self.base_sec = None
        f.seek(self.off)
        raw = f.read(0xC00)
        hk = keys["header_key"]
        hdr = xts_decrypt(hk, 0, raw[:0x400]) + raw[0x400:]
        if hdr[0x200:0x204] == b"NCA3":
            hdr = hdr[:0x400] + xts_decrypt(hk, 2, raw[0x400:0xC00])
        elif hdr[0x200:0x204] == b"NCA2":
            hdr = hdr[:0x400] + b"".join(xts_decrypt(hk, 0, raw[0x400 + 0x200 * i:0x600 + 0x200 * i]) for i in range(4))
        else:
            raise SystemExit("%s: not an NCA once decrypted with this header key" % self.name)
        self.hdr = hdr
        self.content_type = hdr[0x205]
        self.title_id = "%016x" % u64(hdr, 0x210)
        self.key_gen = max(hdr[0x206], hdr[0x220]) - 1 if max(hdr[0x206], hdr[0x220]) else 0
        kaek = hdr[0x207]
        self.key = None
        rights = hdr[0x230:0x240]
        if any(rights):
            src, wrapped = tickets.get(rights, (None, None))
            if wrapped is None:
                self.key_why = "no ticket for its rights id"
            elif "titlekek_%02x" % self.key_gen not in keys:
                self.key_why = "prod.keys has no titlekek_%02x" % self.key_gen
            else:
                self.key = Aes(Aes(keys["titlekek_%02x" % self.key_gen]).ecb_decrypt(wrapped))
                self.key_why = "title key (%s, generation %d)" % (src, self.key_gen)
        else:
            name = "key_area_key_application_%02x" % self.key_gen
            if name not in keys:
                self.key_why = "prod.keys has no " + name
            else:
                area = Aes(keys[name]).ecb_decrypt(hdr[0x300:0x340])
                self.key = Aes(area[0x20:0x30])  # key 2 encrypts the sections
                self.key_why = "key area (%s, generation %d)" % (name, self.key_gen)
        self.sections = [Section(hdr, i) for i in range(4)]

    def _crypt(self, sec, off, n, tmpl=None):
        """Section-relative [off, off + n) from the file, decrypted as the section is; CTR seeks by 16-byte block."""
        base = sec.start * 0x200
        start = off & ~15
        self.f.seek(self.off + base + start)
        raw = self.f.read(((off + n + 15) & ~15) - start)
        if sec.crypt != 1:
            if self.key is None:
                raise SystemExit("%s: encrypted section, no key: %s" % (self.name, self.key_why))
            raw = self.key.ctr((tmpl or sec.ctr)[:8] + ((base + start) >> 4).to_bytes(8, "big"), raw)
        return raw[off - start:off - start + n]

    def plain(self, sec, off, length):
        """The section's own stored bytes at [off, off + length) (a patch section's own storage, for one)."""
        if length > (sec.end - sec.start) * 0x200 - off:
            raise SystemExit("%s: read past the end of %r" % (self.name, sec))
        return b"".join(self._crypt(sec, p, min(CHUNK, off + length - p)) for p in range(off, off + length, CHUNK))

    def bktr_tables(self, sec):
        """A patch section's relocation table ([virtual, physical, is in the patch, end]) and subsection table ([offset, counter value, end])."""
        if sec.reloc is not None:
            return sec
        fh = sec.fh
        roff, rsize, soff, ssize = u64(fh, 0x100), u64(fh, 0x108), u64(fh, 0x120), u64(fh, 0x128)
        if fh[0x110:0x114] != b"BKTR" or fh[0x130:0x134] != b"BKTR" or roff + rsize != soff:
            raise SystemExit("%s: section is not in the patch form read here" % self.name)
        rb, sb = self.plain(sec, roff, rsize), self.plain(sec, soff, ssize)
        reloc = []
        for i in range(u32(rb, 4)):  # a 0x4000-byte header node, then as many 0x4000-byte entry sets
            bk = rb[0x4000 * (i + 1):0x4000 * (i + 2)]
            ne, vend = u32(bk, 4), u64(bk, 8)
            for j in range(ne):  # 0x14-byte entries: virtual offset, physical offset, 0 when the bytes are the base's, next virtual offset
                e = bk[0x10 + 0x14 * j:]
                reloc.append([u64(e), u64(e, 8), u32(e, 16), u64(e, 0x14) if j + 1 < ne else vend])
        reloc.sort()
        for i in range(len(reloc) - 1):
            reloc[i][3] = min(reloc[i][3], reloc[i + 1][0])
        reloc[-1][3] = u64(rb, 8)
        subs = []
        for i in range(u32(sb, 4)):
            bk = sb[0x4000 * (i + 1):0x4000 * (i + 2)]
            for j in range(u32(bk, 4)):  # 0x10-byte entries: offset, counter value at +0xC
                e = bk[0x10 + 0x10 * j:]
                subs.append([u64(e), u32(e, 0xC)])
        subs.append([u64(sb, 8), u32(fh, 0x140)])  # after the patch data (the tables) the section's own counter
        subs.sort()
        for i in range(len(subs) - 1):
            subs[i].append(subs[i + 1][0])
        subs[-1].append((sec.end - sec.start) * 0x200)
        sec.reloc, sec.subs = reloc, subs
        return sec

    def bktr(self, sec, off, length):
        """The patch section's virtual bytes at [off, off + length): its own storage, or the base game's where the table says so."""
        if self.base is None:
            raise SystemExit("%s: a patch section needs the base game's file (--base)" % self.name)
        self.bktr_tables(sec)
        reloc, subs, virts, offs = sec.reloc, sec.subs, [r[0] for r in sec.reloc], [s[0] for s in sec.subs]
        out = bytearray()
        while length:
            r = reloc[bisect.bisect_right(virts, off) - 1]
            if not r[0] <= off < r[3]:
                raise SystemExit("%s: offset 0x%x is outside the patch's relocation table" % (self.name, off))
            n = min(length, r[3] - off, CHUNK)
            phys = r[1] + (off - r[0])
            if not r[2]:
                out += self.base.plain(self.base_sec, phys, n)
            else:
                done = 0
                while done < n:
                    s = subs[bisect.bisect_right(offs, phys + done) - 1]
                    m = min(n - done, s[2] - (phys + done))
                    out += self._crypt(sec, phys + done, m, sec.ctr[:4] + s[1].to_bytes(4, "big") + b"\0" * 8)
                    done += m
            off += n
            length -= n
        return bytes(out)

    def sec_read(self, sec, off, length):
        return self.bktr(sec, off, length) if sec.crypt == 4 else self.plain(sec, off, length)

    def find(self, fs_type):
        return next((s for s in self.sections if s.present and s.fs_type == fs_type and not s.sparse), None)

    def pfs0(self, sec):
        """{name: (offset, size)} of a PFS0 section (ExeFS)."""
        h = self.sec_read(sec, sec.data_off, 0x10)
        if h[:4] != b"PFS0":
            raise SystemExit("%s: no PFS0 header in its section (wrong key?)" % self.name)
        cnt, sts = u32(h, 4), u32(h, 8)
        tab = self.sec_read(sec, sec.data_off + 0x10, 0x18 * cnt + sts)
        names, base, out = tab[0x18 * cnt:], sec.data_off + 0x10 + 0x18 * cnt + sts, {}
        for i in range(cnt):
            out[cstr(names, u32(tab, i * 0x18 + 0x10))] = (base + u64(tab, i * 0x18), u64(tab, i * 0x18 + 8))
        return out

    def romfs(self, sec):
        """[(path, size, offset in the section)] of a RomFS section."""
        h = self.sec_read(sec, sec.data_off, 0x50)
        if u64(h, 0) != 0x50:
            raise SystemExit("%s: no RomFS header in its section (wrong key?)" % self.name)
        dirs = self.sec_read(sec, sec.data_off + u64(h, 0x18), u64(h, 0x20))
        files = self.sec_read(sec, sec.data_off + u64(h, 0x38), u64(h, 0x40))
        data = sec.data_off + u64(h, 0x48)
        out, stack = [], [(0, "")]
        while stack:
            d, prefix = stack.pop()
            child, file = u32(dirs, d + 8), u32(dirs, d + 12)
            while file != 0xFFFFFFFF:
                name = files[file + 0x20:file + 0x20 + u32(files, file + 0x1C)].decode("utf-8", "replace")
                out.append((prefix + name, u64(files, file + 16), data + u64(files, file + 8)))
                file = u32(files, file + 4)
            while child != 0xFFFFFFFF:
                name = dirs[child + 0x18:child + 0x18 + u32(dirs, child + 0x14)].decode("utf-8", "replace")
                out.append((prefix + name + "/", 0, 0))
                stack.append((child, prefix + name + "/"))
                child = u32(dirs, child + 4)
        return sorted(out)


def open_nsp(args):
    """The NCAs of the .nsp; with --base first the base game's, whose program RomFS an update's patch sections read over."""
    keys = load_keys(args.keys)
    tickets = {}  # from title.keys beside prod.keys: rights id = title key, unwrapped
    tpath = os.path.join(os.path.dirname(os.path.abspath(args.keys)), "title.keys")
    if os.path.exists(tpath):
        for rid, key in load_keys(tpath).items():
            if len(rid) == 32 and len(key) == 16:
                tickets[bytes.fromhex(rid)] = ("title.keys", key)

    def container(path):
        f = open(path, "rb")
        entries = read_pfs0(f)
        tk = dict(load_tickets(f, entries))
        tk.update(tickets)
        ncas = []
        for e in entries:
            if e["name"].endswith(".nca"):
                n = Nca(f, e, keys, tk)
                if e["name"].endswith(".cnmt.nca"):
                    n.content_type = 1
                ncas.append(n)
        return ncas

    ncas = container(args.nsp)
    if getattr(args, "base", None):
        base_prog = next(n for n in container(args.base) if n.content_type == 0)
        for n in ncas:
            for s in n.sections:
                if s.present and s.crypt == 4:
                    n.base, n.base_sec = base_prog, base_prog.find(0)
    return ncas


def pick(ncas, args, fs_type):
    """The NCA to read: named with --nca, else the program one (type 0) that has a section of this kind, else any that has."""
    if getattr(args, "nca", None):
        return next((n for n in ncas if n.name.startswith(args.nca)), None)
    for n in sorted(ncas, key=lambda n: n.content_type != 0):
        if n.find(fs_type) is not None:
            return n
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keys", required=True, help="prod.keys")
    ap.add_argument("--nsp", required=True, help="the .nsp to read")
    ap.add_argument("--base", help="an update's --nsp: the base game's .nsp, for its patch file system")
    ap.add_argument("--nca", help="the NCA's file name prefix")
    ap.add_argument("command", choices=["info", "romfs", "exefs", "extract"])
    ap.add_argument("path", nargs="?", help="extract: a RomFS path")
    ap.add_argument("--grep", help="romfs: only the paths matching this regular expression (case-insensitive)")
    ap.add_argument("--out", help="romfs: a listing file; exefs, extract: the output file or folder")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ncas = open_nsp(args)

    if args.command == "info":
        for n in ncas:
            print("%s  %d bytes  type %s  title %s" % (n.name, n.size, CONTENT_TYPES.get(n.content_type, n.content_type), n.title_id))
            print("    key: %s" % n.key_why)
            for s in n.sections:
                if s.present:
                    print("    %s%s" % (s, "  (over the base game)" if s.crypt == 4 and n.base else ""))
        return 0

    if args.command == "exefs":
        n = pick(ncas, args, 1)
        if n is None:
            raise SystemExit("no NCA with an ExeFS")
        sec = n.find(1)
        files = n.pfs0(sec)
        for name, (off, size) in files.items():
            h = n.sec_read(sec, off, 0x40)
            print("%-16s %9d bytes  %s" % (name, size, "lz4-compressed, %d bytes plain" % u32(h, 0x14) if h[8] else "plain"))
        if args.path:  # exefs NAME --out FILE: the module decompressed
            off, size = files[args.path]
            h = n.sec_read(sec, off, 0x40)
            if h[8]:  # the 0x40-byte header of a compressed ExeFS member: u32 offset, u32 size, u8 flags[8], u32 compressed, u32 plain
                d = lz4.block.decompress(n.sec_read(sec, off + u32(h), u32(h, 0x10)), uncompressed_size=u32(h, 0x14))
            else:  # a plain member is the file itself
                d = n.sec_read(sec, off, size)
            with open(args.out, "wb") as fo:
                fo.write(d)
            print("%s: %d bytes written to %s" % (args.path, len(d), args.out))
        return 0

    if args.command == "romfs":
        n = pick(ncas, args, 0)
        if n is None:
            raise SystemExit("no NCA with a RomFS")
        rx = re.compile(args.grep, re.I) if args.grep else None
        tree = n.romfs(n.find(0))
        lines = ["%-12d %s" % (size, path) for path, size, _ in tree if rx is None or rx.search(path)]
        text = "\n".join(lines) + "\n"
        if args.out:
            with open(args.out, "w", encoding="utf-8") as fo:
                fo.write(text)
            print("%d of %d entries written to %s" % (len(lines), len(tree), args.out))
        else:
            print(text, end="")
        return 0

    # extract
    if not args.path or not args.out:
        raise SystemExit("extract needs a path and --out DIR")
    n = pick(ncas, args, 0)
    if n is None:
        raise SystemExit("no NCA with a RomFS")
    sec = n.find(0)
    path = args.path.strip("/")
    hits = [(p, size, off) for p, size, off in n.romfs(sec) if p == path or p.startswith(path + "/")]
    if not hits:
        raise SystemExit("nothing in the RomFS at %s" % path)
    total = 0
    for p, size, off in hits:
        if not size:
            continue
        dst = os.path.join(args.out, *p.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as fo:
            pos = 0
            while pos < size:
                chunk = n.sec_read(sec, off + pos, min(CHUNK, size - pos))
                fo.write(chunk)
                pos += len(chunk)
        total += size
        print("%-12d %s" % (size, p))
    print("%d files, %d bytes, written under %s" % (sum(1 for p, s, _ in hits if s), total, args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
