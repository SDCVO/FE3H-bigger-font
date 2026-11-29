@echo off
rem Set the dialogue font size of Fire Emblem: Three Houses (update 1.2.0) for Eden.  Examples:
rem   set-dialogue-font.cmd 20        20 %% bigger      set-dialogue-font.cmd 0        back to the original
rem   set-dialogue-font.cmd --size 48                  (whole-number sizes: 40 original, 46 = +15 %%)
rem   set-dialogue-font.cmd 30 --shift 60              and the dialogue's text 60 px further left (sizes above 40 only)
rem Needs the game program of update 1.2.0 as extract\exefs_update\main (see README.md, "Build your own size")
rem and Python 3 with the lz4 package.  Uses .venv\Scripts\python.exe when that exists, else the one of the project
rem folder two levels up (a worktree), else "py -3".
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" if exist "%~dp0..\..\.venv\Scripts\python.exe" set "PY=%~dp0..\..\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=py -3"
%PY% -I "%~dp0tools\set_dialogue_font.py" %*
