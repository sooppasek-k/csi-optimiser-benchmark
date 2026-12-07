@echo off
title OPTIMISER BENCHMARK launcher
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set OMP_NUM_THREADS=1
set OPENBLAS_NUM_THREADS=1
set MKL_NUM_THREADS=1
set NUMEXPR_NUM_THREADS=1
set PY=python
if exist "..\.venv311\Scripts\python.exe" set PY=..\.venv311\Scripts\python.exe
if not exist logs mkdir logs
set /a N=%NUMBER_OF_PROCESSORS%-2
if %N% LSS 2 set N=2
set /a LAST=%N%-1
echo starting %N% shards (one per core, single-threaded numpy) ...
for /L %%i in (0,1,%LAST%) do start "OPT shard %%i - DO NOT CLOSE" /min cmd /c "%PY% run_opt.py --shard %%i/%N% > logs\opt_shard%%i.txt 2>&1"
echo %N% shards started. Results: results\opt\*.json
timeout /t 15
