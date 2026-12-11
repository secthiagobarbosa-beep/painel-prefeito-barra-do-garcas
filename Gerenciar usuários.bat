@echo off
rem Menu para o administrador cuidar dos usuarios do painel (nao envia nada ao GitHub).
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PY=py -3"
if exist "%LOCALAPPDATA%\Programs\Python\Python314\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
:menu
cls
echo ==============================================
echo   Usuarios do Painel do Prefeito
echo ==============================================
echo   1 - Adicionar usuario
echo   2 - Trocar a senha de um usuario
echo   3 - Remover usuario
echo   4 - Ver a lista de usuarios
echo   5 - Primeira vez: criar a chave do painel
echo   6 - Trocar o perfil de um usuario (Completo ou TV)
echo   0 - Sair
echo.
set "OP="
set "CMD="
set /p "OP=Digite o numero e tecle Enter: "
if "%OP%"=="0" exit /b 0
if "%OP%"=="1" set "CMD=adicionar"
if "%OP%"=="2" set "CMD=senha"
if "%OP%"=="3" set "CMD=remover"
if "%OP%"=="4" set "CMD=listar"
if "%OP%"=="5" set "CMD=iniciar"
if "%OP%"=="6" set "CMD=perfil"
if not defined CMD goto :menu
if "%CMD%"=="listar" goto :executar
if "%CMD%"=="iniciar" goto :executar
set "NOME="
set /p "NOME=Nome do usuario: "
if not defined NOME goto :menu
%PY% usuarios.py %CMD% "%NOME%"
goto :fim
:executar
%PY% usuarios.py %CMD%
:fim
echo.
echo Se algo mudou, agora peca para publicar.
pause
goto :menu
