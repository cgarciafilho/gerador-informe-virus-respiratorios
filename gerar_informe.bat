@echo off
rem Launcher of the bulletin generator: drag the files of the round onto this file.
rem sys.path (incl. app\) is fixed by python\python314._pth; the interpreter ignores PYTHONPATH/PYTHONHOME of the machine.
rem The call below stays outside any ( ) block: dragged file names often carry parentheses, as in "export (1).dbf".
chcp 65001 >nul
cd /d "%~dp0"
"%~dp0python\python.exe" -m arrastar %*
echo.
pause
