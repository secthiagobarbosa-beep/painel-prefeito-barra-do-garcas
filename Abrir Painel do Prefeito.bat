@echo off
rem Abre o Painel do Prefeito em tela cheia (Microsoft Edge, modo quiosque).
rem Se config.json tiver "url_publica" (ex.: https://usuario.github.io/repo/), abre essa
rem pagina da internet; senao abre o arquivo local. Para sair do modo quiosque: Alt+F4.
chcp 65001 >nul
set "PAINEL=%~dp0Painel do Prefeito.html"
set "CONFIG=%~dp0config.json"
set "URL="
if exist "%CONFIG%" (
    for /f "usebackq delims=" %%U in (`powershell -NoProfile -Command "try { $u = (Get-Content -Raw -Encoding UTF8 $env:CONFIG | ConvertFrom-Json).url_publica; if ($u -and $u -match '^https://') { $u } } catch {}"`) do set "URL=%%U"
)
if not defined URL (
    if not exist "%PAINEL%" (
        echo O arquivo "Painel do Prefeito.html" ainda nao existe. Execute executar_coleta.bat primeiro,
        echo ou preencha "url_publica" no config.json.
        pause
        exit /b 1
    )
    rem Monta a URL file:/// com a codificacao correta (espacos, acentos).
    for /f "usebackq delims=" %%U in (`powershell -NoProfile -Command "([System.Uri]::new($env:PAINEL)).AbsoluteUri"`) do set "URL=%%U"
)
if not defined URL (
    start "" "%PAINEL%"
    exit /b 0
)
reg query "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe" >nul 2>&1
if errorlevel 1 (
    start "" "%URL%"
) else (
    start "" msedge --kiosk "%URL%" --edge-kiosk-type=fullscreen --no-first-run
)
exit /b 0
