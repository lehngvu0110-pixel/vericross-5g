@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist .venv\Scripts\vericross.exe goto run
echo Cai dat lan dau, can mang va Python 3.10 tro len. Mat vai phut...
py -3 -m venv .venv || python -m venv .venv || goto loi
.venv\Scripts\python -m pip install -q ".[camera]" || goto loi
:run
.venv\Scripts\python -m vericross menu
goto :eof
:loi
echo Khong cai duoc. Tai Python tai https://www.python.org/downloads/ (nho tich Add python.exe to PATH) roi chay lai.
pause
