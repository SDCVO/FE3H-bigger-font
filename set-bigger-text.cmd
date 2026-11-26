@echo off
rem Build the combined text mod of Fire Emblem: Three Houses (update 1.2.0) and install it in Eden: one mod with bigger
rem dialogue, menus and other text.  Examples:
rem   set-bigger-text.cmd                         the defaults: dialogue +30 %%, menus +18.75 %%, other text +12.5 %%
rem   set-bigger-text.cmd --labels 6.25           another step for the text that the program sizes itself
rem   set-bigger-text.cmd 0                       remove the mod
rem It replaces the dialogue mod and the UI scale mod of this project in Eden with the one combined mod.
rem Needs the game program of update 1.2.0 as extract\exefs_update\main and Python 3 with the lz4 package.
rem Uses .venv\Scripts\python.exe when that exists, else "py -3".
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=py -3"
%PY% -I "%~dp0tools\set_bigger_text.py" %*
