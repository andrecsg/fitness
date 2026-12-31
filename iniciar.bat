@echo off
rem Abre o Fitness Dashboard. O ambiente Python fica fora do OneDrive.
cd /d "%~dp0"
set "VENV=%LOCALAPPDATA%\fitness-dashboard\venv"
if not exist "%VENV%\Scripts\python.exe" (
  echo Preparando o ambiente pela primeira vez...
  python -m venv "%VENV%" || goto erro
)
"%VENV%\Scripts\python.exe" -c "import flask" 2>nul || "%VENV%\Scripts\python.exe" -m pip install -r requirements.txt || goto erro
echo Para encerrar o site, feche esta janela.
"%VENV%\Scripts\python.exe" app.py %* || goto erro
exit /b 0
:erro
echo.
echo Nao foi possivel iniciar o site. Veja a mensagem acima.
pause
exit /b 1
