@echo off
REM Build CRATOR Local Agent (Windows)

IF NOT EXIST .venv (
	echo Creating virtual environment...
	python -m venv .venv
)
call .venv\Scripts\activate

echo Installing build dependencies...
pip install --upgrade pip
pip install pyinstaller fastapi uvicorn[standard] python-multipart

echo Building executable...
pyinstaller --clean --noconfirm agent\pyinstaller.spec

echo Done. Find the executable under dist\CRATORAgent\CRATORAgent.exe
pause


