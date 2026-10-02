@echo off
REM Build Full Agent (Agent EXE + Main EXE)

IF NOT EXIST .venv (
	echo Creating virtual environment...
	python -m venv .venv
)
call .venv\Scripts\activate

echo Installing build dependencies...
pip install --upgrade pip
pip install pyinstaller

echo Building CRATORAgent.exe ...
pyinstaller --clean --noconfirm agent\run_server.py --name CRATORAgent

echo Building CRATORRunner.exe ...
pyinstaller --clean --noconfirm main.py --name CRATORRunner

echo Done. Find executables in the dist\ folder.
pause


