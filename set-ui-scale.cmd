@echo off
rem Scale the text that Fire Emblem: Three Houses (update 1.2.0) draws from its layouts (menus, battle HUD, choices, hints).  Examples:
rem   set-ui-scale.cmd 18.75        18.75 %% bigger      set-ui-scale.cmd 0        back to the original
rem   (steps of 6.25: 6.25, 12.5, 18.75, 25, 31.25, ...)   The dialogue is not affected by this; it has its own mod.
rem Needs the game program of update 1.2.0 as extract\exefs_update\main and Python 3 with the lz4 package.
rem Uses .venv\Scripts\python.exe when that exists, else the one of the project folder two levels up (a worktree), else "py -3".
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" if exist "%~dp0..\..\.venv\Scripts\python.exe" set "PY=%~dp0..\..\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=py -3"
%PY% -I "%~dp0tools\set_ui_scale.py" %*
