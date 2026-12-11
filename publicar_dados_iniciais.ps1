# Cria UMA VEZ a branch 'dados' (commit unico, sem pai) no GitHub com o banco local CIFRADO (monitor.db.enc).
# Pre-requisito: o repositorio existe no GitHub e este projeto tem o remoto 'origin':
#   git remote add origin https://github.com/<usuario>/<repo>.git
# Uso:    powershell -ExecutionPolicy Bypass -File publicar_dados_iniciais.ps1
# Se a branch 'dados' ja existir no remoto o script PARA (ela guarda o banco da nuvem);
# use -Forcar so se quiser mesmo substitui-la pelo banco local.
param([switch]$Forcar)
$ErrorActionPreference = 'Stop'
$pasta = Split-Path -Parent $MyInvocation.MyCommand.Path
$banco = Join-Path $pasta 'dados\monitor.db'

function Invoke-Git {
    # Funcao simples: $args repassa tudo ao git (ex.: -A) sem o PowerShell interpretar.
    $saida = & git @args
    if ($LASTEXITCODE -ne 0) { throw "git $($args -join ' ') falhou (codigo $LASTEXITCODE)" }
    return $saida
}

if (-not (Test-Path $banco)) { throw "Banco nao encontrado: $banco" }
python (Join-Path $pasta 'verificar_db.py') $banco
if ($LASTEXITCODE -ne 0) { throw "O banco local nao e um SQLite valido." }
Set-Location $pasta
Invoke-Git remote get-url origin | Out-Null

# Nunca depender de uma branch local 'dados'.
& git rev-parse --verify --quiet refs/heads/dados | Out-Null
if ($LASTEXITCODE -eq 0) { throw "Existe uma branch local 'dados'. Renomeie ou apague-a antes (git branch -m dados dados_antiga)." }

# Branch remota: 0 = existe, 2 = nao existe, outro = erro (rede/credencial).
$remoto = & git ls-remote --exit-code --heads origin dados
$codigo = $LASTEXITCODE
$argumentoPush = @()
if ($codigo -eq 0) {
    $shaRemoto = ($remoto -split "\s+")[0]
    if (-not $Forcar) { throw "A branch 'dados' ja existe no remoto (sha $shaRemoto). Nada foi alterado. Use -Forcar para substitui-la." }
    Write-Host "Substituindo a branch 'dados' remota (sha atual: $shaRemoto)"
    $argumentoPush = @("--force-with-lease=refs/heads/dados:$shaRemoto")
} elseif ($codigo -ne 2) {
    throw "Nao foi possivel consultar o remoto (git ls-remote codigo $codigo)."
}

$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ('dados_' + [guid]::NewGuid().ToString('N'))
Invoke-Git worktree add --detach $tmp HEAD | Out-Null
try {
    Set-Location $tmp
    Invoke-Git rm -rq -f . | Out-Null
    Invoke-Git clean -fdxq | Out-Null
    # Na branch publica vai SO o banco cifrado (chave em segredo\chave_painel.txt ou CHAVE_PAINEL).
    python (Join-Path $pasta 'cripto_banco.py') cifrar $banco (Join-Path $tmp 'monitor.db.enc')
    if ($LASTEXITCODE -ne 0) { throw "Nao foi possivel cifrar o banco (rode 'Gerenciar usuarios.bat', opcao 5, se ainda nao ha chave)." }
    Invoke-Git add -A | Out-Null
    $arvore = (Invoke-Git write-tree | Select-Object -First 1).Trim()
    $sha = (Invoke-Git -c user.name='Monitor Prefeito' -c user.email='monitor-prefeito@users.noreply.github.com' commit-tree $arvore -m 'dados: carga inicial' | Select-Object -First 1).Trim()
    Invoke-Git push @argumentoPush origin "${sha}:refs/heads/dados" | Out-Null
    Write-Host "Branch 'dados' publicada (commit $sha). Agora rode o workflow (Actions > Run workflow)."
} finally {
    Set-Location $pasta
    & git worktree remove --force $tmp
}

