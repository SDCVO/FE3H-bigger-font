# How the dialogue text is drawn, and how the mod changes it

Research notes for Fire Emblem: Three Houses, update 1.2.0 (program build id `89048449ba238c8cf565518b83bf02d3`). Addresses are `main+0x…`, relative to the start of the game program `main`. Everything below was read from the program and the game's files; what could be checked in game was checked in game (Eden emulator, English version). No game data is reproduced here.

Read "The game's own text windows" to find where the dialogue font size lives, "The mod" for the edits, and "Line reach" for the one thing bigger text cannot solve on its own.

## Game file facts (verified on the European update 1.2.0 and the base game)
### Packages

- Base: title `010055d009f78000`; program NCA `8e079aa8…` (ExeFS + 11.77 GB RomFS). Update: patch NCA `13748496…` (ExeFS 23 MB + 575 MB patch RomFS, BKTR).
- **Update 1.2.0 `main` build ID = `89048449ba238c8cf565518b83bf02d3`** (same as Peanuts documents). Base v0 build ID = `cecf500cea4c214c46abd94d133939c4`. In this NSO layout the build ID is the 16 bytes at module header +0x40.
- Decoded 1.2.0 `main`: `extract/exefs_update/main` (NSO file), segments in `extract/exefs_update/main_split/`. Memory layout: text `main+0x0`..`0xafe320` (11,526,944 B), ro `main+0xaff000` (15,616,080 B), data `main+0x19e4000` (858,656 B).
- NSO header as this game has it (differs from public docs): u32 flags at +0xC (bits 0..2 = segments are LZ4 blocks), 12-byte records {file offset, memory offset, size} at +0x10/+0x20/+0x30, compressed sizes at +0x60. First block starts at file offset 0x101. Each LZ4 block must be handed to the decoder as its own exact slice.
- Update RomFS (merged): 3,965 entries = base + `patch1`…`patch4/` (loose override files) + `patch4/INFO0.bin` (0x120-byte entries {u64 entry number, u64 size, u64 stored size, u64 compressed, char path[0x100]}), `INFO1.bin` (0x118-byte entries, loose script files), `INFO2.bin` (two counts).
- Update replaces `patch4/nx/ui/font/font00_JPN.g1t.gz`, `font02_CHN.g1t.gz`, `UTF8TBL_JPN/CHN/CNF.bin` — **not the Latin font**.

### The archive (base game RomFS)

- `DATA0.bin` = index of 31,160 slots × 32 bytes `{u64 offset, u64 length, u64 stored length, u64 compressed}`; 26,350 non-empty. `DATA1.bin` = 6.94 GB, contents at 0x80 alignment.
- Compressed entries = Koei Tecmo chunked zlib (`kt_gz` in `kt_link.py`).
- Files start with a u32 type. Type 1 and 0x0C = message text (dialogue, UTF-8); their contents are the game's script text, and the tools here never print them. Other types: 0x02 tables, 0x03 models, 0x07 character bundles with G1T.
- Named core entries (from INFO0): 0 `common/common/msgdata.bin`, 1 `scrdata.bin`, 6 `nx/data/fixed_data.bin` (binary tables, no field names), 9–62 `fixed_*.bin`.
- UI textures by screen: `nx/ui/200_title/…`, `nx/ui/400_abbey/…` (entries 6038–6073, per-language variants).
- **Text files (type 1 and 0x0C)**, format read from entry 1 (`scrdata.bin`, `extract/core/entry_1.bin`, 6.5 MB, plain): header {u32 type, u32 count = 100, u32 offsets[count]} to 100 blocks, one per language group, not in order and 0 / −1 for empty ones; blocks hold sub-tables (`08 00 00 00`, count, offsets) and **NUL-terminated UTF-8 strings with `0x0A` as the line break; every string is stored twice in a row**. English = the first block with strings (offset 0x91dfc; a copy follows at 0x134b98). One string is one page of dialogue: 3,801 strings, 5,509 lines; lines per string 1: 2,668, 2: 698, 3: 289, **4: 146**; line length mostly 45–59 characters, longest 65. Languages by block: English, German (longest 61), French (64), Spanish (101), Italian (65), Korean, two Chinese. Japanese blocks have up to 5 lines per string. `tools/line_reach.py` counts them without printing any text.

### Fonts (bitmap glyph sheets; no TTF/OTF/BFFNT anywhere in the game or program)

- Sheets (G1T "GT1G0600", DXT5, chunked zlib): 71 `font00_JPN` (4096×4096), **72 Latin (4096×512)**, 73 `font02_CHN`, 74, 75. Tables (`UTF8TBL_*.bin`, u32 per character = UTF-8 bytes, in sheet order): 76 JPN (3,736), **77 Latin (510, 358 used)**, 78, 79 CHN, 80, 81, 82 CNF (1,024).
- Decoded Latin sheet: `extract/font/entry_72.png`; table `extract/font/entry_77.bin`.
- Latin sheet layout (measured):
  - row 0 (y 0–51): 52 icon glyphs, 48 px cells
  - rows 1–2 (y 52–155): **large ASCII set, 52×52 cells, 78 per row**, `'!'`…`n`, then `o`…`~` + a box. Cap height 43 px, x-height 30 px, tallest glyphs touch top and bottom.
  - rows 3–8 (from y=156): **small set, 48×52 cells, 85 per row**, indexed by table 77 (space = 0 …), 438 used. Cap height 30 px.
  - bottom band (y 468–511): 18 larger digits/signs.

### Layout files (NintendoWare-style, little-endian, custom)

- 52 SARC archives, entries 30776–30827 (92 layouts): battle HUD, some abbey minigames, conversation **choice** lines. No layout exists for the dialogue box.
- Format notes are in `nw_layout.py`. Font size per text pane = `FontXYSize`, two floats (the community's documented knob). Conversation choice lines: 44 and 40 px.
- Community caveat: enlarging causes clipping unless pane size / shadow are adjusted.

### Community research (summary)

- Before this project no font-size mod existed and nobody had located the dialogue font size. Glyph-sheet replacement has been done once (THAT issue #1).
- Mod packaging: loose-file override via `romfs/mods/` + regenerated `INFO0.bin`/`INFO2.bin` (koeipy `pack_info.py`), or plain `romfs` folder for emulators.
- Links: https://github.com/three-houses-research-team/THAT/issues/1 · https://github.com/3096/koeipy · https://github.com/three-houses-research-team/Throne-of-Knowledge/wiki/Editing-the-UI · https://github.com/three-houses-research-team/Throne-of-Knowledge/wiki/Script-&-Tool-Patching · https://github.com/bqio/FE3H-Text-Simulator · https://github.com/Raytwo/G1Tool

## Program reverse engineering (1.2.0 `main`)
All game code is in `main`; `subsdk0` (NVIDIA shader compiler), `subsdk1` (movie player) and `sdk` (Nintendo SDK) are stock modules, identical in base and update.

### Relocations, class descriptors, vtables

- `arm64_re.Image.relocate()` applies the module's 71,869 relative relocations (MOD0 → dynamic → table; entries {where, type 0x403, value}) into `im.rel`; `im.ptr(a)` reads a relocated u64, `im.vtable(a, n)` lists a vtable. Pointer tables in the file read all zero without this.
- Object classes are reached through **class-descriptor slots** in bss (e.g. `main+0x1aab140`): the slot holds a pointer to the descriptor; `descriptor + 0x10` is the vtable pointer stored in objects (`obj[0]`), a second base's vtable may be at `descriptor + 0x120`.
- Text-window class: descriptor slot `main+0x1aab140` → vtable `main+0x1a25fe8` (slot 0xE0 = init `main+0x388fc0`, 0x98 = `main+0x38e720`, 0xA8 = `main+0x38e760`, 0x140 = `main+0x389080`). Second base slot `main+0x1aab148`.
- Text-part control class (0xE8-byte object made in scene constructors): descriptor slot `main+0x1aa8b78` → vtable `main+0x19f0b18`: slot 0x70 = init `main+0x7e1720`, 0x80 = **parts factory `main+0x3883f0`**, 0x88 = load layout `main+0x7e32b0`, 0x98 = `main+0x1a4570`.
- Layout names are held in relocated global slots (e.g. `main+0x1aa8b50` → `"btl_phase.bflyt"`); `_slot.py --strings '\.bflyt$'` maps each name to the function that loads it.

### How text windows are made

1. `main+0x3873a0(textManager, &entry)` = slot index `entry − 30776`: the text manager keeps one slot per layout archive entry (0x18 bytes each; `+0x140` = the layout). `main+0x387310/0x387340` index the 32 "named" layouts (entries 30798–30828 + 0x7B27). Text manager = `[main+0x1aa8b40]`.
2. A scene allocates a control object (`main+0xa9b2b0(size, 0x30)`, `main+0x5df1c0` ctor, vtable from a descriptor slot) and calls `main+0x7e0d00(ctrl, &params, …, layout, 0, 0, &paramsBlock, x7)` → `ctrl->vt[0x70]` = `main+0x7e1720` (builds a 0x138-byte parameter block, finds the pane **by name** with the section iterator `main+0x7e1190`) → factory.
3. **Factory `main+0x3883f0(x0, x1, x2, w3 = section tag, x4 = pane section, x5, x6)`**: `'txt1'` (0x31747874) → allocate 0x1D0 (`main+0x7e0a00`), base init `main+0x7f6090`, then the window's own init `main+0x388fc0` (builds the rectangle list `+0x190/+0x198` from the parameter block). Other tags go to the generic factory `main+0x7e2f00`.
4. The "pane record" is the **BFLYT `txt1` section itself in memory**. Base init `main+0x7f6090` copies `section+0x70` → `window+0xF8` and `section+0x74` → `window+0xFC` (× 2/3 in 720p mode when flag bit 4 of `section+0x5F` is set). So **`window[0xF8]` = the pane's font size as stored at `txt1+0x70`** — there is no code that writes it with an immediate store (which is why the store search failed).
5. Begin text `main+0x3897a0` draws with glyph cell = **2 × `txt1+0x70`**.

`txt1` section as this game has it (`cnv_choice_win.bflyt`, pane `c_text_00`): tag, size, `01 00 ff 00`, name[0x18] at +0x0C, `+0x24` `'p'`, `+0x25` `'c'` (alignment bytes), translate at +0x2C, rotate +0x38, scale +0x3C, **size (w, h) at +0x44 (880 × 44)**, font size at +0x4C/+0x50 (44, 44), u16 pair at +0x54 (42, 42), u32 +0x58, colour at +0x6C, **font size again at +0x70/+0x74 (44, 44)**, +0x84: 1, 1, −1, 1, 1.

Consequence: a layout font size of 44 gives an 88 px glyph cell. The Latin glyphs of the "small" set are only 30 px tall (cap height) inside a 52 px cell, Japanese kana/kanji fill it; that is the real reason English text looks small.

### Which code draws dialogue text (how it was found)

The answer is in "The game's own text windows" below: the event scene's own *label windows* (integer font size at +0x290, drawn through the generic size routine). The notes in this section are the reasoning that led there.

- Only the 92 BFLYT layouts (entries 30776–30827) contain text panes, and their small font sizes (26, 28) belong to battle HUD numbers (`p_num_*`, `p_txt_contents_*`, …). **No layout pane is a dialogue text pane.** So the dialogue box (which has no layout) must be drawn through the *generic* path, not through layout windows:
  - **Generic set size `main+0x389a10(text, fontSource, &{w, h}, colour, useResolutionScale, …)`** (91 call sites): `text[0x40] = text[0x44] = size × (2/3 in 720p)`, advance `= size × 48/52`, line-pitch scale `= size / 52`.
  - `main+0x392fe0(text, string, n)`: a fixed 38 px variant (18 call sites).
  - followed by layout `main+0x389d60` / `main+0x38b970` / `main+0x38dc40`, the glyph list `main+0x396b80`, and `main+0x385860(list, command, effect, −1)` to submit.
- Known generic-path sizes: 26 (`main+0x11a9e0`, `main+0x11c310`: single-line measuring), 28 (`main+0x320b80`), 40 (`main+0x478fc0`: the dialogue scene's labelled control box, 576×88), 38 (`main+0x392fe0`).
- Conversation system = `main+0x470000`…`main+0x490000`: `main+0x47d830` builds the **choice** window (archive entry 30780, `cnv_choice_*`), `main+0x47bad0` draws its up-to-3 lines with begin text, `main+0x47f2e0` uses `cnv_txt_attention`. Region `main+0x1a3000`…`main+0x1ab800` = per-part helper classes of a layout (init = `main+0x387540` + animation names via `main+0x3883c0`, draw = `main+0x39dbe0`). `main+0x6a4890` = status popup builder (17 KB, uses `p_cnv_win_mes` as its window part).
- `main+0x1b29f0(layout, "part name")` = find a part by name. `main+0x5c5e40` = draw a window frame (747 call sites). `main+0x5c4760(list, frameId, &rect)`.

### Other established facts

- Screen size getters: `main+0x53b720`/`0x53b740` width/height, `0x53b770/0x53b780` the same for a second mode, table `main+0xcb9f50` = {1920, 1080, 1280, 720}, mode global `main+0x1a361e8`. (Earlier note calling `0x53b720` "measures the text" was wrong.)
- Advance factor K = **48.0** (`main+0xcb7b64`).
- Text-object defaults are set by `main+0x38fbf0` (not `0x38fa50`, which resets a small state struct): font sheet entry = table `main+0xce7350` indexed by the mode in `text[0x158]` (71 = JPN sheet, 72 = Latin), default cell 52×52, advance 48, pitch 1.0, 1920, 11.0; modes 0 and 11 (mask 0xE01) use width 26 / advance 26 / 13.0 (Japanese ruby handling).
- Message lookups: `main+0x3f7de0(id)` → common message string.

### Dead ends

- Stores to `[reg, #0xF8]`: none relevant (the value is copied by `main+0x7f6090`).
- No font-size strings, no embedded layouts, no dialogue layout anywhere in the program or archive.
- `main+0x4cf510`, `0x83bd0`, `0x836a0`, `0x8a2b6c`, `0x91d800`, `0x4f60`, `0x564ee0`, `0x7f6090`-external `str s,[x,#0xf8]` sites: unrelated objects.
- KTGL 2D debug console (`main+0x9da080`, `main+0x9d50d0`): engine debug text.
- A 512 px wrap width of the dialogue: there is none. `[+0x2b0]` is a character limit and the size routine clears the engine's word-wrap flag (see "Label window drawing" and "Line reach").

## The game's own text windows (label windows)
- Class family with a **string at +0x80 (0x200 chars), integer font size at +0x290, colour at +0x288, a character limit at +0x2b0 (−1 = 512), visible flag at +0x2d4**. Base "draw label" method **`main+0x5ee2e0`** (vtable slot 0x1B0; `main+0x5ee304` is its continuation): size = `(float)[+0x290] × [main+0xcb7e4c]` where the factor is **1.05 for Latin languages and 1.0 for CJK** (Latin also gets a (−2, −15) offset and parameter 12.0 instead of 20.0); then `main+0x389a10(text, 0, &{size,size}, colour [+0x288], 0, …)`, `main+0x389d60` with the screen width, `main+0x38b970` (its w3 is `[+0x2b0]`, or 512 when that is −1: a **limit on the number of characters, not a width**), `main+0x397a50` glyph list, `main+0x385860` submit. So this is the **generic path** (`main+0x389a10`).
- Class descriptors (slots → descriptor → vtable): `main+0x1aaf1b8` → `0x1a2d678` → vtable `0x1a2d688` (the event-scene label window, slot 0x1A8 = `main+0x479ed0`, 0x1D0 = `main+0x479490`); `main+0x1aaf0e0` → vtable `0x1a2d8a8`; `main+0x1aaf2b8` → `0x1a2da80`; `main+0x1aaf2c8` → `0x1a2dc10`. Setters: `main+0x5ee2a0(this, dx, dy)`, `main+0x5ee2b0` (clear string).
- Constructors in the event-scene code set the label size to **40**:
  - `main+0x4789d0` (label window, colour 8): `main+0x478a30 mov w8, #0x28` → `[+0x290]`; `main+0x478a50` `mov w8, #0x41a00000` (20.0) → `[+0x294]`. Created through `main+0x5dfa5c` (in `main+0x5df9a0`, virtual).
  - `main+0x47aaf0` (composite text window of the event scene: two label windows at +0x450 and +0xC78, a 0x400 text buffer at +0x744, three 512×512 render targets): `main+0x47ab98 mov w26, #0x28` → `[+0x6e0]` and `[+0xf08]` (the two labels' +0x290), colour 8, 20.0. Called from `main+0x45eb30` (class `0x1a2d8a8`, created by `main+0x461070`) and `main+0x47fc20`; both are created by the event-scene manager constructor `main+0x50daf0` (also creates `main+0x46cca0` → `main+0x46b280` → `main+0x49b890`).
  - `main+0x479ed0` sets its own label to size 34, colour 0x89 (a different, smaller label of the same window).
- So the dialogue is drawn with **40 × 1.05 = 42 px cells** in English (cap height ≈ 24 px), 40 px in Japanese. Other constant generic sizes found in the same area: 34 (`main+0x479ed0`), 40 (`main+0x478fc0`, labelled box).

## The mod: edits, measured geometry, packaging
Builds live in `dist/<name>/` (`mod/exefs/89048449BA238C8CF565518B83BF02D3.ips`, `mod/cheats/89048449ba238c8c.txt`, `README.txt`). The IPS offset of an edit is main+0x100; the cheat line is `02000000 <main+ADDR> <word>`. `make_patch.py` edit syntax: `main+ADDR:NEW:OLD:description` (OLD is verified) and `--show LO:HI` prints the patched disassembly.

- **The dialogue font size is a build parameter**: `set-dialogue-font.cmd PERCENT` (or `--size N`, `0` = remove, `--build-only`, `--quiet`, `--show`) runs `tools/set_dialogue_font.py`, which builds `dist/FE3H-dialogue-font-size<N>/` and installs it in Eden as `%APPDATA%\eden\load\010055D009F78000\FE3H-dialogue-font-size<N>`, removing other `FE3H-dialogue-font*` mods there. Sizes 40..58 (58 ≈ +45 %); whole numbers, so percentages step by 2.5 % (44 = +10, 46 = +15, 48 = +20, 50 = +25, 52 = +30 %). The size is read when the event-scene windows are built (`main+0x50fcc0` → `main+0x50daf0` → …), so the game must be restarted after a change. No live in-game slider (would need the objects' run-time addresses or new code). Three lines fit up to about +45 %, but from about +15 % on the longest lines reach the portrait's frame, more with every step (see "Line reach").
  - Size edits: `main+0x478a30` `mov w8, #N` and `main+0x47ab98` `mov w26, #N` (`52800000 | N<<5 | reg`).
  - **Line pitch fix (sizes above 40)**: 27 words in the label-draw routine (list `PITCH_FIX` in the script), described below. The first version was wrong (it removed every line after the first, seen in game) and is corrected; covered by `tools/test_pitch_fix.py` (emulation, 704 cases, 0 mismatches).

- **Measured geometry** (1080p game px; `tools/dialogue_box.py` / `tools/measure_text.py` on screenshots taken in Eden at 5760×3240, 3 screenshot px per game px). Light text area of the dialogue box: y 795..998, lower border from y ≈ 1000. First text line's ink top ≈ 837 for every size (top-anchored). Line pitch = cell + 12 (Latin): 54.2 at size 40, 64.5 at 50, 66.5 at 52. Third line's ink bottom: 978 (size 40), ≈ 1009 (50), ≈ 1016 (52) → **at +25 % and +30 % the third line runs under the lower border** (seen in game at both sizes); 1- and 2-line pages look fine. Without the fix only about +15 % (size 46, third line ending ≈ 997) stays inside.
  - At +15 %: dialogue line 437×34 → 500×39 px; name plate and the `ZL Log` / `X Auto-Advance` hints unchanged.
  - The same pages at +25 % and +30 % keep their line breaks (seen in game: pages with 1, 2 and 3 lines kept them): the lines get wider, never more (see "Line reach").

- **Label window drawing (corrected addresses).** The label-draw routine is **`main+0x5ee2e0`** (prologue saves d8–d10, x19–x24, x27, x28; 64 KB stack buffer; vtable slot 0x1B0 of the label classes: vtables `0x1a2ebc8`, `0x1a2d688`, `0x1a2edb0`, base `0x1a2d4a0`); `main+0x5ee304` is just the continuation after the stack reservation. Slot 0x1C0 of the same vtables is `main+0x5ee5b0`, a per-frame scroll/reveal step (uses `[+0x2b0]`, `[+0x2b4]`, `[+0x2d0]`, mode `[+0x38] == 2`), not size dependent.
  In the draw: `s1 = (float)[+0x290]` (size); CJK keeps 20.0 and Latin uses 12.0 as the **extra line spacing, which exists twice**: (a) `fmov s1, #20.0` / `fmov s1, #12.0` is live across to the size call — it is its **second float argument** (`main+0x389a10(text, 0, &cell, colour, 0, 0, 0, v0 = 0, v1 = spacing)`), stored by it as `text+0x58` (scale × v1), and the command-building layout `main+0x38b970` advances each new line by `text[0x44] + text[0x58]` (`main+0x38d9d8`, also `main+0x38d8dc`); (b) `[+0x294]` (20.0 / 12.0) is the third float argument of the measuring layout `main+0x389d60(text, string, &maxW, 1, 0, cell, cell, spacing, screenW)`, whose line accumulator adds `cell + spacing` (`main+0x38ac24`, `main+0x38b260`). The float arguments of `main+0x389d60` are sizes, not x/y. **The dialogue label does not wrap.** (An earlier note said it wrapped at 512 px: wrong. The 0x200 at `main+0x5ee468` is the size of the buffer the string is copied into, and the 0x200 at `main+0x5ee510` is the character limit of `main+0x38b970`.) The engine can wrap: in `main+0x38b970` the test at `main+0x38d8ac` (`ldrb w8, [x19, #0x84]; cbz → no wrap`) starts a new line when pen + next glyph would pass s9 — but the size routine `main+0x389a10` **clears that flag `text+0x84` unconditionally** (`main+0x389bbc strb wzr, [x19, #0x84]`) and nothing on the label's path sets it again. Seen in the screenshots: lines of 648 px (original) and 837 px (+30 %) drawn in one piece. So line breaks come only from the text, and bigger text makes lines **wider**, never more (see "Line reach").
  - The fix rewrites the Latin branch in place: CJK checks compressed to the same decisions (`Latin iff (flag[0x16a04] and [0xae] == 0) or (mode ≠ 0 and not (mode in 9..11 and (!flag or [0xae])))`), 54.0 kept in s4 and 12.0 in s5 (caller-saved, unused there; a trampoline at `main+0x5ee3d0` sets them on the direct Latin entry from `main+0x5ee394`), then `cell = size × 1.05`, `spacing = min(12, 54 − cell)` (`fsub s1, s4, s2; fmin s1, s1, s5`), stored to `[+0x294]`; the position code shifted up by one slot (the old `fmov s1, #12.0` slot now holds its `stp`), the two size stores merged into `stp s2, s2, [x22]` at the CJK entry `main+0x5ee418`, and `main+0x5ee41c` reloads `s1 = [+0x294]` so the size call gets the same spacing (CJK: 20.0 from `[+0x294]`). Result: identical for sizes ≤ 40 and for CJK; for bigger Latin sizes the pitch stays 54 px, so three lines end at ≈ 837 + 108 + 0.86·N: 985 (46), 988 (50), 990 (52), 993 (56), 995 (58) (spacing becomes negative from size 52 on: −0.6, −4.8, −6.9). Affects every label window of this family with size > 40 (none known besides the dialogue). 54.0 is built with `movz w10, #0x4258, lsl #16` (not an fmov immediate; page `main+0xcb7000` holds 52.0 and 1.05 but no 54.0).
  - `tools/test_pitch_fix.py [--all]` emulates `main+0x5ee364` → the size call → `main+0x5ee45c` on the original and the patched program with unicorn for all 16 modes × flag `[0x16a04]` × `[0xae]` × 11 sizes and compares: s1 and `[+0x294]` equal the expected spacing, `text+0x58` receives it, everything else bit-identical except s4/s5. Gotcha: unicorn returns wrong S registers when the stop address is the `bl` itself; stop at the `bl` instead.

- Packaging facts (read in Eden's `patch_manager.cpp` and `nso.cpp` on the master branch, and Peanuts' `docs/reference/cheats.md`):
  - Eden 0.2 mod: `load/<title id>/<mod>/exefs/<BUILDID>.ips` (also `.pchtxt`), `romfs/`, `cheats/<first 16 hex of build id>.txt`. The IPS file name is the build id as 32 bytes of upper-case hex with trailing zeros cut (`89048449BA238C8CF565518B83BF02D3`), compared case-sensitively. Eden patches a buffer made of the 0x100-byte NSO header followed by the segments at their memory offsets → **IPS offset = main + 0x100**. Mods are listed in the game's add-ons window and can be switched off there.
  - Cheats (Atmosphère, Peanuts, Eden): file named with the first 8 bytes of the build id; **no comment syntax** (only `[title]` and opcodes; `{…}` opens the master cheat). Writes to main's code pages are allowed. `0TMR00AA AAAAAAAA VVVVVVVV` stores T bytes at base(M) + A + reg[R]; T = 2 means 4 bytes, M = 0 is the main module.
  - The program's module id is 32 bytes: `89048449ba238c8cf565518b83bf02d3` + 16 zero bytes.
  - **Atmosphère** (read in its source on GitHub, master, 2026-11-26): IPS patches for a program are taken **only from `atmosphere/exefs_patches/<any folder>/<build id>.ips`**. `ldr_patcher.cpp` hands the loader the directory `exefs_patches`; `ams::patcher::LocateAndApplyIpsPatchesToModule` (`libraries/libstratosphere/source/patcher/patcher_api.cpp`) then walks `/atmosphere/<dir>/<*>/<*>.ips` for every NSO it loads, with no look at the title ID. A file counts when its name is hex digits in either case (an even number of them, at most 64) followed by a lower-case `.ips` and equals the module's 32-byte build ID when the bytes it leaves out are zero (`IsIpsFileForModule`, `MatchesModuleId`), so `89048449BA238C8CF565518B83BF02D3.ips` passes. The offsets count from the NSO header, and records inside the header are not applied (`NsoPatchesProtectedSize = NsoPatchesProtectedOffset = sizeof(NsoHeader)`). `atmosphere/contents/<title id>/exefs/` is something else: an overlay of replacement modules and `.stub` files on the program's code file system (`fs_code.cpp`, `SdCardRedirectionCodeFileSystem`), which never looks at `.ips` files. A patch placed there, as this project's first readme told, is ignored. With the patch in `exefs_patches` the mod was seen working on that console at +30 %.
  - **Peanuts Native does not emulate the code.** It rewrites the program once, when the game is built, into code that runs natively on the phone. Its cheat engine does write into main's code at run time (with the game's threads stopped, refusing only words the rewriter changed or moved), but that is not a safe way to carry this patch: installed as a cheat, the 29 words were written at start and the game crashed at the first dialogue page, inside the patched routine, with a store to an unmapped address at `main+0x5ee3f8`, where the patch puts an `fsub`. The same words run in Eden and in the emulation tests. The supported way in is a mod: the Eden zip (`exefs/<build id>.ips`, a `cheats` folder and a readme), added under **Mods & Cheats › Add** (the app takes anything with an `exefs`, `exefs_patches` or `romfs` folder for a mod: `dev/peanuts/mods/CheatImport.java`, `modPath`); **Build with mods** then applies the IPS before the rewrite and starts a separate build of the game. Seen working that way on one device at +30 %. A `cheats/` folder inside such a mod belongs to its code there and is used only together with the modded build.

## Line reach: how far the long lines go
- The box in 1080p px: light area x 254..1558, y 795..998. Text ink starts at **x = 387**. The **portrait's frame** begins at x ≈ 1347 for y 800..840, has a corner ornament that reaches x ≈ 1333 at y 870..880, and from y ≈ 900 runs diagonally away: x ≈ y + 453 (1373 at y 920, 1423 at y 970, 1442 at y 990). Room for text: **946 px on the first two rows, 1012 px on the third**, 1171 px to the end of the light area. (Measured in the three screenshots of one scene; other portraits were not seen.)
- Measured line widths (ink): original 544 / 537 / 403 (the three-line page), 648 / 316 and 437; at +30 % 714 / 700 / 525, 837 / 411, 567; at +25 % 680 / 670 / 500. Widths grow with the cell (±1 %). About 13.6..15.8 px per character at the original size.
- Width model (`tools/line_reach.py`): width at 42 px cells = 0.7219 × Σ(ink width of the line's glyphs in the sheet's 48×52 cells, alpha > 40) + 3.81 × (characters − 1). Fitted to the six lines above (residuals ≤ 4 px; leaving each line out of the fit, it was predicted within 6 px). The engine's advances evidently follow the glyph ink widths.
- English text: 3,801 pages, 5,509 lines. At the original size the longest line is 855 px and ends at x = 1242, 91 px before the frame. Per size (`py -I tools/line_reach.py`):

| size | lines reaching the frame | by more than 40 px | by more than 100 px | longest line ends at x |
|---|---|---|---|---|
| 40 (+0 %) | 0 | 0 | 0 | 1242 |
| 44 (+10 %) | 0 | 0 | 0 | 1328 |
| 46 (+15 %) | 114 (2 %) | 0 | 0 | 1371 |
| 48 (+20 %) | 482 (9 %) | 120 (2 %) | 0 | 1413 |
| 50 (+25 %) | 788 (14 %) | 478 (9 %) | 29 | 1456 |
| 52 (+30 %) | 1,161 (21 %) | 770 (14 %) | 298 (5 %) | 1499 |
| 54 (+35 %) | 1,514 (28 %) | 1,128 (20 %) | 609 (11 %) | 1542 |
| 56 (+40 %) | 1,765 (32 %) | 1,476 (27 %) | 898 (16 %) | 1584 (32 lines leave the light area) |
| 58 (+45 %) | 1,952 (35 %) | 1,733 (31 %) | 1,249 (23 %) | 1627 (302 lines leave the light area) |

- So a fourth line can never appear, but at +30 % about a fifth of the English lines (roughly from 53 characters on) run into the portrait's frame: 14 % of all lines by more than two characters, 5 % by more than five. At +25 % a seventh, at +20 % a twelfth (2 % by more than two characters), at +15 % 2 % by at most two characters, at +10 % none. The pages seen in game while testing only had short lines (at most 47 characters), which is why nothing of it showed there. These are computed estimates, not seen in game; pages without a portrait have more room, and which pages show one is not in the text. Not known: whether the text is drawn over the portrait or hidden behind it.
- 146 English lines sit on a fourth row of their page at every size, the original game included, so the game handles a fourth row by itself (scrolling? not checked).

## Tools (in `tools/`)
| File | What it does |
|---|---|
| `nx_extract.py` | NSP → NCA headers, ExeFS, RomFS listing/extraction; `--base` reads an update's patch file system (BKTR) merged over the base |
| `kt_link.py` | The game's LINKDATA archive (DATA0.bin index + DATA1.bin): `scan`, `get INDEX --out FILE`, `grep` |
| `kt_info.py` | The update's `patch4/INFO0.bin` (archive index number → path) |
| `nso_tools.py` | NSO0 module → text/ro/data segments (`split`), `strings`, `find` |
| `nw_layout.py` | Layout archives (`sarc`, `layouts --boxes`, `extract`, `dump`) |
| `kt_g1t.py` | Koei Tecmo G1T 0600 textures: `info`, `decode --out PNG`, `cells` |
| `nsp_inspect.py` | Unencrypted NSP container listing |
| `arm64_re.py` | Program analysis (now also `relocate()`/`ptr()`/`vtable()` for relocated pointer tables): `info`, `disasm ADDR --count N`, `xref ADDR --len N`, `callers ADDR --depth N`, `func ADDR --calls`, `strings --grep RE`, `ptr ADDR`, `range LO HI`, `floats V`, `imm V --lo --hi`. Index cached in `extract/exefs_update/main.re.npz` |
| `kt_findstyle.py` | Scans the archive for records shaped like a text style (none found) |
| `_*.py` | Scratch helpers: `_funcimms.py` (functions with given immediates), `_callsites.py FUNC` (args at call sites), `_dis.py LO HI` (annotated disassembly, decodes floats hidden in integer instructions), `_stores.py OFF`, `_covers.py OFF` (wider stores covering an offset), `_fpwriters.py OFF...`, `_writers.py LO HI OFF...`, `_floatctx.py V` |

Typical call: `py -I tools/arm64_re.py --main extract/exefs_update/main disasm main+0x3897a0 --count 40`

## Mod tools (in `tools/`)
| File | What it does |
|---|---|
| `set_dialogue_font.py` | Builds and installs one size: `set-dialogue-font.cmd PERCENT` (project root) or `--size N`, `0` removes, `--no-pitch-fix`, `--build-only`, `--quiet`, `--show LO:HI`, `--eden-dir`. Holds the size edits and the list `PITCH_FIX` |
| `make_patch.py` | Edits → IPS patch + Atmosphère cheat + `README.txt` in `dist/<name>/`; verifies the build id and the original words |
| `test_pitch_fix.py` | Emulates the patched label-draw code (unicorn) against the original: `--all` = 704 cases, default 440; 0 mismatches |
| `line_reach.py` | Counts, per font size, how many English dialogue lines reach the portrait's frame (needs `extract/core/entry_1.bin`) |
| `make_release.py` | `--version 1.0.0 [--sizes 52 50 48] [--out releases]`: builds the sizes and writes one zip per size and platform to `releases/v<version>/`, each with a README |
| `check_release.py` | Checks a release folder: every zip holds what it should, each cheat = its patch, and the label-draw code emulated with the program as each patch leaves it |
| `measure_text.py`, `dialogue_box.py` | Text box sizes / text lines vs. the box's light area in a screenshot |

Scratch helpers for the program: `_find.py REGEX [--lo --hi --func --ctx --limit]` (instruction search, whole program, grouped by function) · `_callers.py FUNC…` (unique caller functions with site counts) · `_funcs.py LO HI [--only-text]` (functions with refined boundaries) · `_slot.py [--strings RE]` (global pointer slots and who loads them) · `_entries.py` (archive entry numbers passed to the layout loader) · `_sizes.py [--all]` (size pairs at `main+0x389a10` call sites) · `_para.py` (calls of the paragraph routine `main+0x38dc40`) · `_labelsize.py LO HI` (stores to a label window's font size field) · `_dis.py LO HI` (plain disassembly, good with `grep`).

Measuring lines in a screenshot: the text's ink starts at x = 387 and the columns run to x ≈ 1225 (beyond that: a faint seam of the parchment at x ≈ 1237 and the "continue" icon at x 1237..1293, y 927..977); rows 828..996; dark = under 60 % of the background brightness.

Constant generic sizes found with `_sizes.py`: {26,26} at `main+0x11a2d4`, `0x11aa50`, `0x11c4a4` (single-line measuring), {40,40} at `main+0x479088` (conversation scene's labelled box), {32,32} at `main+0x526890`, {30,30} at `main+0x5d7d94`, {35.08,24} at `main+0x5d1b78`; the other ~80 sites take the size from registers/struct fields.
