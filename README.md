# FE3H Bigger Dialogue Font

Bigger, easier to read dialogue text for the **English version of _Fire Emblem: Three Houses_** (Nintendo Switch, update 1.2.0).

The mod is a small code patch: it changes 29 instructions of the game program and replaces no game files. The dialogue text is drawn 30 % larger than in the original game, and the lines sit closer together, so a page of three lines still fits inside the dialogue box. Nothing else changes: the name plate, the hints under the box, menus and all other text stay as they are.

![The same dialogue page in the original game and with the mod at +30 %](docs/images/dialogue-original-and-plus30.png)

## Downloads

Two zips on the [1.0.0 release page](https://github.com/SDCVO/FE3H-bigger-font/releases/tag/v1.0.0), both for +30 %. Each holds the same patch, an IPS file for the game program, and a `README.txt` with the install steps.

| For | Zip |
|---|---|
| Eden (Windows, Android) and Peanuts Native (Android) | [Download](https://github.com/SDCVO/FE3H-bigger-font/releases/download/v1.0.0/FE3H-dialogue-font-v1.0.0-30pct-eden.zip) |
| Atmosphère (modded console) | [Download](https://github.com/SDCVO/FE3H-bigger-font/releases/download/v1.0.0/FE3H-dialogue-font-v1.0.0-30pct-atmosphere.zip) |

Peanuts takes the Eden zip as it is; there it is added as a mod. Only +30 % is packaged. Any other size from 40 to 58 can be built with the tools below.

## Which size?

This is what a size costs, for anyone who builds another one with the tools below. The dialogue does not wrap text by itself: every line is exactly as long as its words. In the original game the longest English line ends about 90 px (at 1080p) before the frame of the portrait on the right. Bigger text makes every line longer, so from a certain size on the long lines run into that frame.

| Size | Dialogue lines that reach the portrait's frame | Of those, by more than 40 px (two or three characters) | By more than 100 px |
|---|---|---|---|
| Original game | 0 | 0 | 0 |
| +20 % (size 48) | 9 % | 2 % | 0 |
| +25 % (size 50) | 14 % | 9 % | 0.5 % |
| +30 % (size 52) | 21 % | 14 % | 5 % |

These are estimates for all 5,509 English dialogue lines, computed from the widths of the game's glyphs, not something seen in game. Pages without a portrait have more room. [`tools/line_reach.py`](tools/line_reach.py) computes the numbers.

## Requirements

- _Fire Emblem: Three Houses_ with update **1.2.0**. Its program has the build id `89048449ba238c8cf565518b83bf02d3`; on any other version of the game the patch would change different instructions, so do not use it there.
- Made for the **English** version. The other European languages (French, German, Italian, Spanish) go through the same code, so it should work there too, but that is untested, and their lines are longer, so more of them reach the portrait.
- Not for Japanese, Chinese or Korean: the text gets bigger there too, but the narrower line spacing is not applied, so a third line would run under the box.

## Install

**Eden (Windows, Android)**

1. Copy the folder `FE3H-dialogue-font-size<N>` from the zip into the game's mod folder, `%APPDATA%\eden\load\010055D009F78000\` on Windows, so that it holds `exefs` and `cheats`. On Android it is the same folder inside Eden's user data folder.
2. Keep only one `FE3H-dialogue-font` folder there, or switch the others off in the game's add-ons window.
3. Start the game again: the size is read when the game builds its dialogue windows.

**Atmosphère (modded console)**

1. Copy the folder `atmosphere` from the zip to the root of the SD card, so that it merges with the `atmosphere` folder that is already there. It adds the patch as `atmosphere/exefs_patches/FE3H-dialogue-font/89048449BA238C8CF565518B83BF02D3.ips` and a cheat file with the same edits under `atmosphere/contents/010055D009F78000/cheats/`.
2. Close the game completely if it is open, then start it. The patch in `exefs_patches` is applied by itself at every start of the game.

Atmosphère reads IPS patches only from `atmosphere/exefs_patches/<any folder>/`. A patch file in `atmosphere/contents/<title ID>/exefs/` is ignored: that folder is for replacement program modules. The cheat file is not needed; where Atmosphère starts cheats switched off it does nothing, and where they start on it finds the words already in place.

**Peanuts Native (Android)**

Use the same zip as for Eden. Peanuts does not emulate the game's code: it rewrites the program once, when the game is built. So the mod goes in as a mod, not as a cheat. A cheat added on its own crashed the game at the first dialogue page.

1. If a cheat file of this mod (`89048449ba238c8c.txt`) is among the game's cheats on its own, switch it off or delete it.
2. Hold the game's cover until its page opens, open **Mods & Cheats** (on a narrow screen: the **Game** tab, then **Mods & Cheats**) and pick **Mods** at its top.
3. Tap **Add** and pick the zip, or its extracted folder. The mod appears in the list, turned on, as "Code: needs a build with mods".
4. The app builds the game with the mod in it by itself. The **Build with mods** row shows the progress and then **Ready**, or **Failed** with its reason. Until it reads **Ready**, the game starts without the mod.

The cheat file inside the mod's folder belongs to the mod: Peanuts uses it only together with the built game, where it has nothing left to change. Do not add it as a cheat on its own.

To remove the mod, delete what you copied (Eden, Atmosphère) or switch the mod off (Peanuts). The save file is not touched.

## Status

- Eden: tested in game, in English, on a Windows PC at +15 % and +25 % (a three-line page measured on a screenshot) and on an Android handheld at +30 %.
- Peanuts Native: seen working on one Android device at +30 %, with the package added as a mod under **Mods & Cheats** and built in with **Build with mods**. Added as a cheat file on its own, an earlier package crashed the game at the first dialogue page.
- Atmosphère: seen working on one modded console (a Switch Lite) at +30 %, with the patch in `exefs_patches`, where the zip puts it. In `contents/<title ID>/exefs/` it did nothing, because Atmosphère ignores IPS files there.
- Not checked: the dialogue log and other text the game draws with the same windows.

## How it works

- The dialogue is drawn by the event scene's own *label windows*. Their font size is an integer that two instructions set to 40; the European languages draw it 1.05 times larger, in 42 px cells. The mod changes the 40 into 52.
- With bigger cells the game's fixed extra spacing of 12 px pushes a third line under the lower border of the box. The mod makes that spacing `min(12, 54 − cell)` px, so lines stay 54 px apart at every size.
- Both zips hold the patch twice: as an IPS patch for the game program and as a cheat that writes the same words into memory. In the Atmosphère zip they sit where the console looks for them (`exefs_patches` and the title's `cheats` folder); in the Eden zip in a mod folder with `exefs` and `cheats` inside. Peanuts builds the IPS patch into the game and uses the cheat only together with that build.

Addresses, measurements and the whole path that led there are in [docs/RESEARCH.md](docs/RESEARCH.md).

## Build your own size

Any size from 40 (the original) to 58 can be built, in steps of 2.5 %: `set-dialogue-font.cmd 35` builds +35 %.

1. Install Python 3.8 or newer with the packages `lz4`, `numpy`, `pillow`, `capstone` and `unicorn`.
2. From your own copy of the game, read out the program of update 1.2.0. The tools need your `prod.keys` next to your `title.keys` and only read them:

   ```
   py -I tools/nx_extract.py --keys prod.keys --nsp "<update 1.2.0>.nsp" exefs main --out extract/exefs_update/main
   ```

   For the line statistics (`tools/line_reach.py`) the font sheet, its character table and the English script data are needed as well:

   ```
   py -I tools/kt_link.py --keys prod.keys --nsp "<base game>.nsp" get 72 --out extract/font/entry_72.bin
   py -I tools/kt_g1t.py decode extract/font/entry_72.bin --out extract/font/entry_72.png
   py -I tools/kt_link.py --keys prod.keys --nsp "<base game>.nsp" get 77 --out extract/font/entry_77.bin
   py -I tools/kt_link.py --keys prod.keys --nsp "<base game>.nsp" get 1 --out extract/core/entry_1.bin
   ```

   `extract/` is not part of the repository.
3. Build and install a size: `set-dialogue-font.cmd PERCENT` on Windows (uses `.venv\Scripts\python.exe` when it exists, else `py -3`), or `py -I tools/set_dialogue_font.py PERCENT`. `0` removes the mod; `--build-only` only writes `dist/FE3H-dialogue-font-size<N>/`.
4. Check and package:

   ```
   py -I tools/test_pitch_fix.py --all       emulates the patched dialogue drawing against the original program
   py -I tools/line_reach.py                 how many dialogue lines reach the portrait at each size
   py -I tools/make_release.py --version 1.0.0
   py -I tools/check_release.py releases/v1.0.0
   ```

## Disclaimer

This is a fan-made mod, not affiliated with or endorsed by Nintendo, Intelligent Systems or Koei Tecmo. You need your own copy of the game. The zips contain only the patch and no game files. Use at your own risk.
