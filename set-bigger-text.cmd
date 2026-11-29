@echo off
rem Build the text mod of Fire Emblem: Three Houses (update 1.2.0) and install it in Eden: one mod with bigger text
rem everywhere, the dialogue's text started further left and five texts solid black.  Examples:
rem   set-bigger-text.cmd                         the defaults: dialogue +30 %% and 60 px further left, menus +18.75 %%,
rem                                               other text +12.5 %%, and black for the dialogue, the Yes / No window, the
rem                                               notice pop-up, the dialogue choices and the tutorial panel
rem   set-bigger-text.cmd --shift 40              the dialogue's text 40 px further left (0: where the game starts it)
rem   set-bigger-text.cmd --name FE3H-bigger-text-v1.0.2   the same, in a folder named after the version, as the release is
rem   set-bigger-text.cmd --no-colour             the text sizes only; --colour-popup 0 leaves one text as it is
rem   set-bigger-text.cmd --labels 6.25           another step for the text that the program sizes itself
rem   set-bigger-text.cmd 0                       remove the mod
rem --shift PX is in whole pixels (or sixteenths of one), up to 255; the parchment has room for about 90.  The number
rem counts the pixels of the screen the game draws at the time: 1080p docked, 720p handheld, where it is half again as
rem much of the screen.  Only the dialogue moves.
rem It replaces every earlier mod of this project in Eden (the dialogue mod, the UI scale mod, earlier combined mods, the
rem text colour mod) with this one.
rem Needs the game program of update 1.2.0 as extract\exefs_update\main and Python 3 with the lz4 package.
rem Uses .venv\Scripts\python.exe when that exists, else the one of the project folder two levels up (a worktree), else "py -3".
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" if exist "%~dp0..\..\.venv\Scripts\python.exe" set "PY=%~dp0..\..\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=py -3"
%PY% -I "%~dp0tools\set_bigger_text.py" %*
