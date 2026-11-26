"""Read-only look at an NSP container: the (unencrypted) file table and the state of each NCA's header.

usage: py -I nsp_inspect.py <file.nsp>
"""
import os
import struct
import sys


def cstr(buf, off):
    end = buf.index(b"\0", off)
    return buf[off:end].decode("ascii", "replace")


def nca_state(f, off, size):
    f.seek(off)
    h = f.read(0x800)
    notes = []
    if h[0x200:0x204] in (b"NCA2", b"NCA3"):
        notes.append("fixed header plaintext at +0x200 (pre-signed-crypto NCA)")
        # content type: 0 program, 1 meta, 2 control, 3 manual, 4 data, 5 publicdata
        notes.append("content type %d" % h[0x205])
        crypto_type = h[0x206]
        kaek_idx = h[0x20B]
        notes.append("crypto type %d, key-area key index %d" % (crypto_type, kaek_idx))
    elif h[:4] in (b"NCA2", b"NCA3"):
        notes.append("fixed header plaintext at +0x0")
    else:
        # header1 (0x000-0x200) and header2 (0x200-0x400) are AES-XTS encrypted with the header key
        notes.append("fixed header 0x000-0x400 encrypted (no plaintext magic)")
    fs_headers = []
    for i in range(4):
        b = h[0x200 + i * 0x10:0x200 + (i + 1) * 0x10]
        if b[1] in (1, 2, 3, 4, 5):  # PFS0, HFS0, RomFS, partition fs, IVFC overlap
            fs_headers.append("fs%d entry at +0x%x" % (i, struct.unpack_from("<Q", b, 8)[0]))
    return "; ".join(notes), fs_headers


def main(path):
    with open(path, "rb") as f:
        hdr = f.read(0x10)
        magic = hdr[:4]
        nf, sts = struct.unpack_from("<II", hdr, 4)
        print("file size %d bytes (%.2f GiB)" % (os.path.getsize(path), os.path.getsize(path) / 2**30))
        print("container magic %r, %d entries, string table %d bytes" % (magic, nf, sts))
        if magic == b"PFS0":
            esz = 0x18
            ents = f.read(nf * esz)
            strtab = f.read(sts)
            base = 0x10 + nf * esz + sts
            get = lambda e, i: struct.unpack_from("<QQI", ents, i * esz)
        elif magic == b"HFS0":
            esz = 0x20
            ents = f.read(nf * esz)
            hts = struct.unpack_from("<I", hdr, 12)[0]
            hashes = f.read(hts)
            strtab = f.read(sts)
            base = 0x10 + nf * esz + hts + sts
            get = lambda e, i: struct.unpack_from("<QQI", ents, i * esz)
        else:
            print("not a PFS0/HFS0 container")
            return 1
        print("data starts at 0x%x" % base)
        for i in range(nf):
            off, size, noff = get(ents, i)
            name = cstr(strtab, noff)
            line = "%-52s %13d bytes (%8.2f MiB)" % (name, size, size / 2**20)
            if name.endswith(".nca"):
                st, fsh = nca_state(f, base + off, size)
                line += "  | " + st
                if fsh:
                    line += " | " + ", ".join(fsh)
            print(line)
            if name.endswith(".cnmt.nca"):
                print("   ^ update / base meta (content metadata) NCA")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
