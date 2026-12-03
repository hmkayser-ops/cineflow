@echo off
cd /d "%~dp0"
echo Feche o servidor CineFlow antes de continuar.
choice /C SN /N /M "Recriar os dados de demonstracao? [S/N]: "
if errorlevel 2 exit /b 0
if not exist .venv (
  python -m venv .venv
  if errorlevel 1 goto erro
)
.venv\Scripts\python -m pip install --quiet --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto erro
.venv\Scripts\python dados_demo.py --resetar
if errorlevel 1 goto erro
pause
exit /b 0
:erro
echo Nao foi possivel recriar os dados. Confira a mensagem acima.
pause
exit /b 1
