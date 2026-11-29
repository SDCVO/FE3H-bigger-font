"""Print the table of text colours that Fire Emblem: Three Houses (update 1.2.0) builds when it starts.

The program gives every text a colour index and the drawing code looks it up in a table at *[main+0x1aa8938]: 32 bits per
entry, alpha, red, green and blue from the top, so the bytes in memory are R, G, B, A. The table is not in the file: the
initialiser main+0x3a2270 writes it from constants in its instructions. This script runs that routine in an ARM64 emulator
(unicorn) and prints what it wrote.

    py -I text_palette.py [--main FILE] [--writers]

--writers adds the instruction that writes each entry (the last of several wins). The dialogue uses entry 8, the Yes / No
window of event scenes entry 46, most framed labels of the menus 46 or 48; tools/set_text_colour.py moves texts to others."""
import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I leaves the script's folder out of the path
import nso_tools  # noqa: E402

SLOT, TABLE = 0x1AA8938, 0x1B11CC0  # the pointer slot, the array it points to (zero in the file: filled when the program starts)
INIT, END = 0x3A2270, 0x3A2D14  # the initialiser, and where its palette part ends (it goes on to other tables there)
BASE, STACK = 0x10000000, 0x20000000  # the program, its stack
ROOM = (0x1B12120 - TABLE) // 4  # entries that fit before the next array the routine writes (a table of floats)


def read(flat, writers=False):
    """[(index, value, [main+address of every instruction that wrote the entry])] of the entries the initialiser wrote"""
    try:
        from unicorn import Uc, UC_HOOK_MEM_WRITE, UC_ARCH_ARM64, UC_MODE_ARM
        from unicorn import arm64_const as R
    except ImportError:
        raise SystemExit("unicorn is not installed in the virtual environment (pip install unicorn)")
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    uc.mem_map(BASE, (max(len(flat), TABLE + 4 * ROOM) + 0xFFF) & ~0xFFF)
    uc.mem_write(BASE, bytes(flat))
    uc.mem_write(BASE + SLOT, struct.pack("<Q", BASE + TABLE))
    uc.mem_map(STACK, 0x10000)
    uc.reg_write(R.UC_ARM64_REG_SP, STACK + 0x8000)
    uc.mem_write(BASE + TABLE, bytes([0xEE]) * (4 * ROOM))  # a fill that no entry has, so that untouched entries show
    by = {}

    def on_write(uc_, access, address, size, value, user):
        for k in range((address - BASE - TABLE) // 4, (address - BASE - TABLE + size + 3) // 4):
            by.setdefault(k, []).append(uc_.reg_read(R.UC_ARM64_REG_PC) - BASE)

    uc.hook_add(UC_HOOK_MEM_WRITE, on_write, begin=BASE + TABLE, end=BASE + TABLE + 4 * ROOM)
    uc.emu_start(BASE + INIT, BASE + END)
    data = bytes(uc.mem_read(BASE + TABLE, 4 * ROOM))
    return [(k, struct.unpack_from("<I", data, 4 * k)[0], by.get(k, [])) for k in range(ROOM) if data[4 * k:4 * k + 4] != b"\xee" * 4]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--main", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "extract", "exefs_update", "main"))
    ap.add_argument("--writers", action="store_true", help="add the instruction that writes each entry")
    a = ap.parse_args()
    flat, _ = nso_tools.flat(open(a.main, "rb").read())
    rows = read(flat, a.writers)
    for k, v, who in rows:
        r, g, b, alpha = v & 255, (v >> 8) & 255, (v >> 16) & 255, v >> 24
        print("%4d  %08x  (%3d, %3d, %3d)  alpha %3d%s" % (k, v, r, g, b, alpha, "   main+%s" % ", main+".join("%x" % w for w in who) if a.writers else ""))
    print("%d entries (0..%d); %d with an alpha below 255" % (len(rows), rows[-1][0], sum(1 for _, v, _ in rows if v >> 24 != 255)))


if __name__ == "__main__":
    main()
