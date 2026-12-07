@echo off
title SENSITIVITY - DO NOT CLOSE
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set PY=python
if exist "..\.venv311\Scripts\python.exe" set PY=..\.venv311\Scripts\python.exe
if not exist logs mkdir logs
%PY% sens.py sap > logs\sens_sap.txt 2>&1
%PY% sens.py etabs > logs\sens_etabs.txt 2>&1
echo done > logs\sens_done.txt
