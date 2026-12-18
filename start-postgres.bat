@echo off
cd /d "%~dp0"
py -3 setup_postgres.py start
pause
