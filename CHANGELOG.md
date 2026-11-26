# Changelog

## 1.0.0 — 2026-11-26

First release.

- Dialogue text 30 % larger for the English version of _Fire Emblem: Three Houses_ with update 1.2.0, as a code patch of 29 instructions.
- The extra line spacing of the dialogue shrinks with the size, so that a page of three lines stays inside the dialogue box.
- One zip for Eden (Windows, Android), which Peanuts Native takes as it is, and one for Atmosphère. In Peanuts the zip is added as a mod under **Mods & Cheats** and built in with **Build with mods**. A cheat file added on its own crashed the game at the first dialogue page, so that is not the way in there.

Known limitations:

- The dialogue does not wrap by itself, so long lines reach the frame of the portrait: about a fifth of the English dialogue lines at +30 %.
- Not for Japanese, Chinese or Korean: there a third line would run under the box.
- Atmosphère: seen working on one modded console (a Switch Lite) at +30 %, with the patch in `exefs_patches`. The same file in `contents/<title ID>/exefs/` does nothing, because Atmosphère ignores IPS files there.
