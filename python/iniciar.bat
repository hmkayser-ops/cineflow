@echo off
chcp 65001 >nul
cd /d "%~dp0"
title CineFlow - Sprint 3
where python >nul 2>&1
if errorlevel 1 (
  echo Instale Python 3.10 ou superior e marque a opcao de adicionar ao PATH.
  pause
  exit /b 1
)
if not exist .venv (
  python -m venv .venv
  if errorlevel 1 goto erro
)
.venv\Scripts\python -m pip install --quiet --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto erro
.venv\Scripts\python dados_demo.py
if errorlevel 1 goto erro
echo.
echo CineFlow em http://127.0.0.1:5000 - Ctrl+C para parar.
echo O banco existente e preservado e atualizado automaticamente.
echo.
start "" http://127.0.0.1:5000
.venv\Scripts\python app.py
if errorlevel 1 goto erro
exit /b 0
:erro
echo.
echo Nao foi possivel iniciar. Confira a mensagem acima e sua conexao com a internet.
pause
exit /b 1
