@echo off
rem Change the colour of the dialogue, of the Yes / No window, of the notice pop-up, of the dialogue choices and of the tutorial
rem panel of Fire Emblem: Three Houses (update 1.2.0) and install it in Eden as a mod of its own, next to the bigger-text mod.
rem Examples:
rem   set-text-colour.cmd                           all five solid black (palette entry 136)
rem   set-text-colour.cmd --dialogue 0 --yesno 137  only the Yes / No window, white (0 leaves a text alone)
rem   set-text-colour.cmd --choices-highlight 136   the highlighted dialogue choice black too (the game draws it yellow to orange)
rem   set-text-colour.cmd 0                         remove the mod
rem Needs the game program of update 1.2.0 as extract\exefs_update\main and Python 3 with the lz4 package.
rem Uses .venv\Scripts\python.exe when that exists, else "py -3".
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=py -3"
%PY% -I "%~dp0tools\set_text_colour.py" %*
