@echo off
title BENCHMARK FRAMES with shear deformation - DO NOT CLOSE
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set PY=python
if exist "..\.venv311\Scripts\python.exe" set PY="..\.venv311\Scripts\python.exe"
echo started %date% %time% > bench_console.txt
%PY% bench_eval.py >> bench_console.txt 2>&1
echo finished %date% %time% >> bench_console.txt
