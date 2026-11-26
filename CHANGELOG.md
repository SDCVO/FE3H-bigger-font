# Changelog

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
