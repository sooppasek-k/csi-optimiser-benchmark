@echo off
title RECHECK best designs - DO NOT CLOSE
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set PY=python
if exist "..\.venv311\Scripts\python.exe" set PY=..\.venv311\Scripts\python.exe
if not exist logs mkdir logs
%PY% recheck.py noshear > logs\recheck_noshear.txt 2>&1
%PY% recheck.py > logs\recheck_shear.txt 2>&1
echo done > logs\recheck_done.txt
