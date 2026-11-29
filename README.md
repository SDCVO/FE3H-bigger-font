# FE3H Bigger Font

Bigger, easier to read text for the **English version of _Fire Emblem: Three Houses_** (Nintendo Switch, update 1.2.0): the dialogue, the menus and the rest of the interface. From version 1.0.2 on, the dialogue's text also starts further left, and five texts are solid black.

The mod is a small code patch: it changes 49 instructions of the game program and replaces no game files.

| Text | With the mod |
|---|---|
| Dialogue | 29.4 % larger (glyph cells of 54.3 px instead of 42 px), the lines sit closer together, so a page of three lines still fits inside the dialogue box, and the text starts 60 px further left, so long lines reach the portrait's frame later |
| Menus | 18.75 % larger: the text the game takes from its layout files (most menus, the battle HUD) |
| Other text | 12.5 % larger: what the program sizes by itself, such as the Yes / No box of a dialogue and pop-ups like the notice on the title screen |
| Black text | The dialogue, the Yes / No window, the notice pop-up, the dialogue choices and the tutorial panel are solid black instead of the game's dark brown and grey. The highlighted dialogue choice keeps its yellow-to-orange gradient. |

Windows, buttons, columns and other positions stay where they are, so where the layout has no room the bigger text runs past an edge or is cut off (see [Known limitations](#known-limitations)).

| What it to look | Unmodded | Modded |
| --- | --- | --- |
|1 line dialogue | ![Unmodded](docs/images/unmodded_1.png) | ![Modded](docs/images/modded_1.png)|
|2 line dialogue | ![Unmodded](docs/images/unmodded_2.png) | ![Modded](docs/images/modded_2.png)|
|3 line dialogue | ![Unmodded](docs/images/unmodded_3.png) | ![Modded](docs/images/modded_3.png)|
| Dialogue choice | ![Unmodded](docs/images/unmodded_4.png) | ![Modded](docs/images/modded_4.png)|
| Tutorial | ![Unmodded](docs/images/unmodded_5.png) | ![Modded](docs/images/modded_5.png)|
| Multiple long lines | ![Unmodded](docs/images/unmodded_6.png) | ![Modded](docs/images/modded_6.png)|
| Speech Bubles | ![Unmodded](docs/images/unmodded_7.png) | ![Modded](docs/images/modded_7.png)|

## Downloads

Two zips on the [1.0.2 release page](https://github.com/SDCVO/FE3H-bigger-font/releases/tag/v1.0.2). Each holds the same patch, an IPS file for the game program, and a `README.txt` with the install steps.

| For | Zip |
|---|---|
| Eden (Windows, Android) and Peanuts Native (Android) | [Download](https://github.com/SDCVO/FE3H-bigger-font/releases/download/v1.0.2/FE3H-bigger-text-v1.0.2-eden.zip) |
| Atmosphère (modded console) | [Download](https://github.com/SDCVO/FE3H-bigger-font/releases/download/v1.0.2/FE3H-bigger-text-v1.0.2-atmosphere.zip) |

Peanuts takes the Eden zip as it is; there it is added as a mod. Only this one combination of settings is packaged. Other settings can be built with the tools below.

Earlier versions stay available for anyone who wants less: [1.0.1](https://github.com/SDCVO/FE3H-bigger-font/releases/tag/v1.0.1) has the three text sizes without the shift and the black text, and [1.0.0](https://github.com/SDCVO/FE3H-bigger-font/releases/tag/v1.0.0) enlarged the dialogue only.

## Requirements

- _Fire Emblem: Three Houses_ with update **1.2.0**. Its program has the build id `89048449ba238c8cf565518b83bf02d3`; on any other version of the game the patch would change different instructions, so do not use it there.
- Made for the **English** version. The other European languages (French, German, Italian, Spanish) go through the same code, so it should work there too, but that is untested, and their lines are longer, so more of them reach the portrait.
- Not for Japanese, Chinese or Korean: the text gets bigger there too, but the narrower line spacing is not applied, so a third line would run under the box. Their text is not moved and keeps its colours.

## Install

**Eden (Windows, Android)**

1. Copy the folder `FE3H-bigger-text-v1.0.2` from the zip into the game's mod folder, `%APPDATA%\eden\load\010055D009F78000\` on Windows, so that it holds `exefs` and `cheats`. On Android it is the same folder inside Eden's user data folder.
2. If an earlier mod of this project is still there (a folder whose name starts with `FE3H-bigger-text` or `FE3H-dialogue-font`), delete it, or switch it off in the game's add-ons window: its edits are part of this mod.
3. Start the game again: the sizes and the dialogue's colour are read when the game builds its text windows.

**Atmosphère (modded console)**

1. Copy the folder `atmosphere` from the zip to the root of the SD card, so that it merges with the `atmosphere` folder that is already there. It adds the patch as `atmosphere/exefs_patches/FE3H-bigger-text/89048449BA238C8CF565518B83BF02D3.ips` and a cheat file with the same edits under `atmosphere/contents/010055D009F78000/cheats/`. These replace the patch and the cheat file of 1.0.1, which have the same names; the patch of 1.0.0, in `atmosphere/exefs_patches/FE3H-dialogue-font/`, can be deleted.
2. Close the game completely if it is open, then start it. The patch in `exefs_patches` is applied by itself at every start of the game.

Atmosphère reads IPS patches only from `atmosphere/exefs_patches/<any folder>/`. A patch file in `atmosphere/contents/<title ID>/exefs/` is ignored: that folder is for replacement program modules. The cheat file is not needed; where Atmosphère starts cheats switched off it does nothing, and where they start on it finds the words already in place.

**Peanuts Native (Android)**

Use the same zip as for Eden. Peanuts does not emulate the game's code: it rewrites the program once, when the game is built. So the mod goes in as a mod, not as a cheat. A cheat added on its own crashed the game at the first dialogue page.

1. If a cheat file of this mod (`89048449ba238c8c.txt`) is among the game's cheats on its own, switch it off or delete it.
2. Hold the game's cover until its page opens, open **Mods & Cheats** (on a narrow screen: the **Game** tab, then **Mods & Cheats**) and pick **Mods** at its top.
3. Tap **Add** and pick the zip, or its extracted folder. The mod appears in the list, turned on, as "Code: needs a build with mods".
4. The app builds the game with the mod in it by itself. The **Build with mods** row shows the progress and then **Ready**, or **Failed** with its reason. Until it reads **Ready**, the game starts without the mod.

The cheat file inside the mod's folder belongs to the mod: Peanuts uses it only together with the built game, where it has nothing left to change. Do not add it as a cheat on its own. Keep one mod of this kind at a time: switch earlier mods of this project off if they are there.

To remove the mod, delete what you copied (Eden, Atmosphère) or switch the mod off (Peanuts). **The save file is not touched**.

## Status

Version 1.0.2:

- Eden, Windows PC, in English, docked: seen in game. Menus and other interface text are bigger; the Yes / No box of a dialogue is bigger (measured on a screenshot); the dialogue's text starts 60 px further left; the dialogue, the Yes / No window and the dialogue choices are black.
- Not seen in game yet: the notice pop-up and the tutorial panel in black, and the version as one package. Its patch holds exactly the edits of the builds that were seen.
- Not checked: handheld mode (720p), where the same 60 px are half again as much of the screen; languages other than English; the dialogue log; and which screens have too little room for the bigger text.

Earlier versions:

- Eden, Android: version 1.0.0 at +30 %.
- Peanuts Native: version 1.0.0, added as a mod and built in with **Build with mods**. The later edits are not tested on Peanuts yet.
- Atmosphère: version 1.0.0 on a Switch Lite, with the patch in `exefs_patches`. The later edits are not tested on a console yet.

## Known limitations

- **Long lines reach the portrait.** The dialogue does not wrap text by itself: every line is exactly as long as its words. In the original game the longest English line ends about 90 px (at 1080p) before the frame of the portrait on the right. Bigger text makes every line longer, so the long ones run into that frame. From 1.0.2 on the dialogue's text starts 60 px further left, which gives every line that much more room before the frame.

  | Dialogue size | Dialogue lines that reach the portrait's frame | Lines that go more than 40 px (two or three characters) into it | Lines that go more than 100 px into it |
  |---|---|---|---|
  | Original game | 0 | 0 | 0 |
  | +20 % (size 48) | 9 % | 2 % | 0 |
  | +25 % (size 50) | 14 % | 9 % | 0.5 % |
  | +29.4 %, text where the game starts it (version 1.0.1) | 20 % | 13 % | 4 % |
  | **+29.4 %, text 60 px further left (this version)** | **11 %** | **4 %** | **one line** |
  | +30 % (version 1.0.0, size 52) | 21 % | 14 % | 5 % |

  These are estimates for all 5,509 English dialogue lines, computed from the widths of the game's glyphs, not something seen in game; the percentages are shares of all lines. Pages without a portrait have more room. [`tools/line_reach.py`](tools/line_reach.py) computes the numbers (`--shift 60` for this version).

- **The shift is one number for both screen modes.** The game draws 1080p docked and 720p in handheld mode, and 60 px of 1280 is half again as much of the screen as 60 px of 1920. The room between the box's ornament and the text in handheld mode is not measured, so a handheld device may need a smaller `--shift`. About 90 px is the most the dialogue box offers at 1080p.

- **Boxes do not grow.** Where the layout has no room, the bigger text runs past an edge or is cut off. Seen in game: on the notice of the title screen the longest line passes the frame of its window by about 10 px. Which other screens have such places has not been surveyed. A single-line label inside a frame that the program draws shrinks back to fit instead, so a long one stays small. `set-bigger-text.cmd --labels 6.25` builds a version with 6.25 % for that kind of text; by the widths of its lines the notice should fit then (computed, not seen in game).

- **Some colours stay.** The tint that the glow leaves on the selected Yes / No option, the yellow-to-orange gradient of the highlighted dialogue choice, and the "B Close" hint in the corner of the tutorial panel (the button hint the game shows everywhere) are not black.

## How it works

The game sizes its text in three ways, and the mod changes each of them. Two more changes are built into the same mod:

- **Dialogue.** The dialogue is drawn by the event scene's own *label windows*. Their font size is an integer that two instructions set to 40; the European languages draw it 1.05 times larger, in 42 px cells. The mod changes the 40 into 46. With bigger cells the game's fixed extra spacing of 12 px pushes a third line under the lower border of the box, so the mod makes that spacing `min(12, 48 − cell)` px: 29 instructions in the routine that draws a dialogue page keep the lines 54 px apart and, from 1.0.2 on, start the text further left.
- **Menus.** Text panes of the game's layout files get their font size in one place, when the pane is initialised. Three instructions there now multiply it by 1.1875 before it is stored; everything that reads it afterwards follows.
- **Other text.** Whatever the program sizes by itself goes through one routine, whose scale factor is the constant 1.0. Two instructions change it to 1.125. The dialogue is sized by the same routine, which is why its font size is 46 and not 52: 46 × 1.125 gives 29.4 %.
- **Dialogue text further left.** In the routine that draws a dialogue page the game moves Latin text 2 px to the left of the window's position. The mod makes that offset depend on the label: 2 px as before, or 62 px when the label's font size is above 40, which after the size change only the dialogue's labels are. It is the same 29 instructions as the line spacing.
- **Black text.** The game gives every text a colour index into a table of 211 colours that it builds at start. Thirteen instructions, each the place where one of the five texts gets its index, now load 136 (black) instead of the game's 8 or 46.

Both zips hold the patch twice: as an IPS patch for the game program and as a cheat that writes the same words into memory. In the Atmosphère zip they sit where the console looks for them (`exefs_patches` and the title's `cheats` folder); in the Eden zip in a mod folder with `exefs` and `cheats` inside. Peanuts builds the IPS patch into the game and uses the cheat only together with that build.

Addresses, measurements and the whole path that led there are in [docs/RESEARCH.md](docs/RESEARCH.md).

## Build your own

`set-bigger-text.cmd` builds one mod and installs it in Eden (uses `.venv\Scripts\python.exe` when it exists, else the `.venv` of the project folder two levels up, as from a git worktree, else `py -3`). Without options it builds version 1.0.2: the three text sizes, the dialogue's text 60 px further left and the black text. `--name FE3H-bigger-text-v1.0.2` gives the folder the name it has in the release.

| Command | Result |
|---|---|
| `set-bigger-text.cmd` | version 1.0.2: dialogue 30 % and its text 60 px further left, menus 18.75 %, other text 12.5 %, five texts black |
| `set-bigger-text.cmd --shift 0 --no-colour` | version 1.0.1: dialogue 30 %, menus 18.75 %, other text 12.5 % |
| `set-bigger-text.cmd --shift 40` | the dialogue's text 40 px further left |
| `set-bigger-text.cmd --no-colour` | the sizes and the shift, with the game's colours |
| `set-bigger-text.cmd --colour-popup 0` | everything, but the notice pop-up keeps the game's colour |
| `set-bigger-text.cmd --labels 6.25` | a smaller step for pop-ups and the Yes / No box, so the title screen's notice fits (the dialogue becomes size 49) |
| `set-bigger-text.cmd --menus 25` | another step for the menus |
| `set-bigger-text.cmd --dialogue 20` | another size for the dialogue |
| `set-bigger-text.cmd 0` | removes the mod |

The steps for menus and other text are multiples of 6.25, because that is what the changed instruction can hold; `--menus 0` or `--labels 0` leaves that part alone, and `--dialogue 0` gives the dialogue no size of its own (it still follows `--labels`, then with the game's own line spacing). The dialogue takes any size from 40 (the original) to 58, in steps of 2.5 %. The shift takes whole pixels or fractions of them in sixteenths, up to 255, and needs the dialogue part: it tells the dialogue's labels apart by a font size above 40. `set-dialogue-font.cmd PERCENT`, `set-ui-scale.cmd PERCENT` and `set-text-colour.cmd` build the parts on their own.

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
3. Build and install: `set-bigger-text.cmd` on Windows, or `py -I tools/set_bigger_text.py`. `0` removes the mod; `--build-only` only writes `dist/<folder>/` (`FE3H-bigger-text-<settings>`, or the name of `--name`).
4. Check and package:

   ```
   py -I tools/test_pitch_fix.py --all --ips dist/FE3H-bigger-text-dialogue30-shift60-menus18.75-labels12.5-black/mod/exefs/89048449BA238C8CF565518B83BF02D3.ips      emulates the line spacing of a built patch against the original program
   py -I tools/test_ui_scale.py --all --ips dist/FE3H-bigger-text-dialogue30-shift60-menus18.75-labels12.5-black/mod/exefs/89048449BA238C8CF565518B83BF02D3.ips       emulates the menu and other text sizing of a built patch
   py -I tools/test_dialogue_shift.py --all --ips dist/FE3H-bigger-text-dialogue30-shift60-menus18.75-labels12.5-black/mod/exefs/89048449BA238C8CF565518B83BF02D3.ips  emulates the dialogue's text further left
   py -I tools/test_text_colour.py --ips dist/FE3H-bigger-text-dialogue30-shift60-menus18.75-labels12.5-black/mod/exefs/89048449BA238C8CF565518B83BF02D3.ips           emulates the colours
   py -I tools/line_reach.py                          how many dialogue lines reach the portrait at each size
   py -I tools/make_release.py --version 1.0.2        builds the two zips of version 1.0.2 again, reproducibly
   py -I tools/check_release.py releases/v1.0.2
   ```

   All four tests also run without `--ips`, on the word lists of the tools themselves. `make_release.py --version 1.0.1` and `--version 1.0.0 --dialogue-only` build the earlier releases again, exactly as published, and `check_release.py` checks them the same way.

## Disclaimer

This is a fan-made mod, not affiliated with or endorsed by Nintendo, Intelligent Systems or Koei Tecmo. You need your own copy of the game. The zips contain only the patch and no game files. Use at your own risk.
