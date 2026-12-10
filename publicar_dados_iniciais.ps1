# Cria UMA VEZ a branch órfã 'dados' no GitHub com o banco local (dados\monitor.db).
# Pré-requisito: o repositório já existe no GitHub e este projeto tem o remoto 'origin'
#   git remote add origin https://github.com/<usuario>/<repo>.git
# Uso: powershell -ExecutionPolicy Bypass -File publicar_dados_iniciais.ps1
$ErrorActionPreference = 'Stop'
$pasta = Split-Path -Parent $MyInvocation.MyCommand.Path
$banco = Join-Path $pasta 'dados\monitor.db'
$json = Join-Path $pasta 'dados\dados_painel.json'
if (-not (Test-Path $banco)) { throw "Banco nao encontrado: $banco" }
Set-Location $pasta
git remote get-url origin | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Configure o remoto 'origin' antes (git remote add origin <url>)." }

$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ('dados_' + [guid]::NewGuid().ToString('N'))
git worktree add --detach $tmp HEAD | Out-Null
try {
    Set-Location $tmp
    git checkout -q --orphan dados
    git rm -rq -f .
    git clean -fdxq
    Copy-Item $banco .
    if (Test-Path $json) { Copy-Item $json . }
    git add -A
    git commit -q -m 'dados: carga inicial'
    git push --force origin dados
    Write-Host "Branch 'dados' publicada. Agora rode o workflow (Actions > Run workflow)."
} finally {
    Set-Location $pasta
    git worktree remove --force $tmp
    git branch -D dados 2>$null | Out-Null
}
