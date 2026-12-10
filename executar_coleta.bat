@echo off
rem Executa a coleta do Monitor Prefeito (compativel com o Agendador de Tarefas).
rem Uso: executar_coleta.bat [--rapido | --completo]   (padrao: --rapido)
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PY=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
if exist "%PY%" (
    "%PY%" "%~dp0coletar.py" %*
) else (
    py -3 "%~dp0coletar.py" %*
)
exit /b %ERRORLEVEL%
