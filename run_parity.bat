@echo off
title PARITY ETABS-SAP2000 - DO NOT CLOSE
rem Builds the same test frame in ETABS 21 and SAP2000 25 and compares the results (about 5-10 min).
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set PY=python
if exist "..\.venv311\Scripts\python.exe" set PY="..\.venv311\Scripts\python.exe"
echo started %date% %time% > parity_console.txt
%PY% parity.py >> parity_console.txt 2>&1
echo finished %date% %time% >> parity_console.txt
echo Finished. See parity_console.txt and results\parity_compare.txt
