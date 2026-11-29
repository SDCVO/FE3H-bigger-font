# Changelog

## 1.0.2 — 2026-11-29

The mod of 1.0.1 with two additions, the dialogue's text started further left and black text, in one mod of 49 instructions. The mod's folder is named after the version, `FE3H-bigger-text-v1.0.2`: emulators such as Eden show a mod under the name of its folder.

- **The dialogue's text starts 60 px further left.** At 1080p the first letter sits at x = 327 instead of 387, in the room the game leaves between the box's left ornament and the text (about 135 px). Long lines reach the portrait's frame later: at this dialogue size 20 % of the English lines reached the frame before and 11 % do now, and 4 % go more than 40 px into it instead of 13 % (computed from the widths of the lines). It is the line spacing fix of the dialogue, laid out anew in 29 instructions instead of 27. Only the dialogue moves: its labels are the only ones with a font size above 40, and Japanese, Chinese and Korean text is not touched. `--shift PX` sets the number of pixels (up to 255; about 90 is the most the box offers at 1080p); `--shift 0` leaves the text where the game starts it.
- **Black text.** The dialogue, the Yes / No window of event scenes, the notice pop-up (such as the notice on the title screen), the dialogue choices that are not highlighted and the tutorial panel of battles are solid black instead of the game's dark brown and grey. The highlighted dialogue choice keeps its yellow-to-orange gradient, and the selected Yes / No option keeps the tint of its glow. 13 instructions, each the place where one of these texts gets its colour index. `--no-colour` leaves the colours as they are; `--colour-dialogue`, `--colour-yesno`, `--colour-popup`, `--colour-choices`, `--colour-highlight` and `--colour-tutorial` take a palette index for one text (`tools/text_palette.py` lists the entries).
- **`set-bigger-text.cmd` builds everything as one mod**, and its defaults are now the three sizes of 1.0.1, the shift of 60 px and the black text; `--name FE3H-bigger-text-v1.0.2` gives the folder the name of the release. Installing it replaces every earlier mod of this project in Eden. `set-bigger-text.cmd --shift 0 --no-colour` builds 1.0.1 again, byte for byte. `set-text-colour.cmd` builds the colours alone, as a mod of their own.
- The launchers also find the Python environment of the project folder from a git worktree of the repository.
- New tests: `tools/test_dialogue_shift.py` and `tools/test_text_colour.py` emulate the changed code against the original program, also in a built patch file (`--ips`). `test_pitch_fix.py --ips` accepts the shifted layout of the line spacing fix.
- `make_release.py` builds every released version again as published (`--version 1.0.0 --dialogue-only`, `--version 1.0.1`, `--version 1.0.2`), each with the `README.txt` that fits it; `check_release.py` checks a folder of zips against what its version holds and runs all four tests on its patch.
- Fixed: `set_dialogue_font.py` crashed instead of printing its message when asked for size 0 while a scale mod was installed.

Known limitations added by this version (those of the earlier versions stay):

- The shift is one number for both screen modes. In handheld mode (720p) the same 60 px are half again as much of the screen as at 1080p, and the room between the box's ornament and the text there is not measured. `--shift` takes a smaller number.
- Some colours stay: the tint that the glow leaves on the selected Yes / No option, the yellow-to-orange gradient of the highlighted dialogue choice, and the "B Close" hint in the corner of the tutorial panel (the button hint the game shows everywhere).

Seen in game, all of it in Eden on a Windows PC, in English, docked: the shift, as an addition to 1.0.1; black text for the dialogue, the Yes / No window and the dialogue choices. Not seen yet: the notice pop-up, the tutorial panel, and the one mod with everything in it (its patch holds exactly the edits of those two builds). None of this on Peanuts Native or Atmosphère yet, and none in handheld mode.

## 1.0.1 — 2026-11-26

The dialogue of 1.0.0, now together with bigger text for the rest of the interface, in one mod of 34 instructions.

- **Menus** 18.75 % larger: the text the game takes from its layout files (most menus, the battle HUD). Three instructions in the initialisation of text panes multiply the font size before it is stored.
- **Other text** 12.5 % larger: what the program sizes by itself, such as the Yes / No box of a dialogue and pop-ups like the notice on the title screen. Two instructions change the scale factor of the routine that sizes all of it.
- **Dialogue** 29.4 % larger instead of 30 %: it is sized by the same routine as the other text, so its font size is 46 instead of 52 (cells of 54.3 px instead of 54.6 px). The line spacing fix of 1.0.0 is built for the new factor and keeps three lines inside the box as before.
- `set-bigger-text.cmd` builds and installs the three parts as one mod; the older tools refuse to run while it is installed, so the dialogue's line spacing cannot drift apart from the other text.
- The emulation tests can now run on a built patch file (`--ips`), and the release check uses that.

Known limitations (those of 1.0.0 and the following):

- Boxes do not grow. Where the layout has no room, the bigger text runs past an edge or is cut off; seen in game on the notice of the title screen, where the longest line passes the frame by about 10 px. `set-bigger-text.cmd --labels 6.25` builds a version with a smaller step for that kind of text.
- The five edits for the menus and the other text are not tested on Peanuts Native or Atmosphère yet; there, only version 1.0.0 was seen working.
- The dialogue does not wrap by itself, so long lines reach the frame of the portrait: about a fifth of the English dialogue lines.
- Not for Japanese, Chinese or Korean: there a third line would run under the box.

## 1.0.0 — 2026-11-26

First release.

- Dialogue text 30 % larger for the English version of _Fire Emblem: Three Houses_ with update 1.2.0, as a code patch of 29 instructions.
- The extra line spacing of the dialogue shrinks with the size, so that a page of three lines stays inside the dialogue box.
- One zip for Eden (Windows, Android), which Peanuts Native takes as it is, and one for Atmosphère. In Peanuts the zip is added as a mod under **Mods & Cheats** and built in with **Build with mods**. A cheat file added on its own crashed the game at the first dialogue page, so that is not the way in there.

Known limitations:

- The dialogue does not wrap by itself, so long lines reach the frame of the portrait: about a fifth of the English dialogue lines at +30 %.
- Not for Japanese, Chinese or Korean: there a third line would run under the box.
- Atmosphère: seen working on one modded console (a Switch Lite) at +30 %, with the patch in `exefs_patches`. The same file in `contents/<title ID>/exefs/` does nothing, because Atmosphère ignores IPS files there.
