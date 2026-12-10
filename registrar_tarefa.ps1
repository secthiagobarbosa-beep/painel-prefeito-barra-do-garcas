# Registra as tarefas agendadas do Monitor Prefeito:
#   "Monitor Prefeito - Coleta rapida"   a cada 30 min, das 06:30 as 19:00, todos os dias (--rapido)
#   "Monitor Prefeito - Coleta completa" todos os dias as 05:30 (--completo)
# Executa apenas com o usuario conectado (sem senha armazenada).
# Uso: powershell -ExecutionPolicy Bypass -File registrar_tarefa.ps1
$ErrorActionPreference = 'Stop'
$pasta = Split-Path -Parent $MyInvocation.MyCommand.Path
$bat = Join-Path $pasta 'executar_coleta.bat'
if (-not (Test-Path $bat)) { throw "Arquivo nao encontrado: $bat" }
# O caminho tem espacos: o Agendador precisa dele entre aspas.
$batAspas = '"' + $bat + '"'
$usuario = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $usuario -LogonType Interactive -RunLevel Limited
$config = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Hours 3) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

# Coleta rapida: inicia as 06:30 e repete a cada 30 min por 12h30 (ultima execucao 19:00).
$acaoRapida = New-ScheduledTaskAction -Execute $batAspas -Argument '--rapido' -WorkingDirectory $pasta
$gatilhoRapida = New-ScheduledTaskTrigger -Daily -At '06:30'
$repeticao = New-ScheduledTaskTrigger -Once -At '06:30' `
    -RepetitionInterval (New-TimeSpan -Minutes 30) -RepetitionDuration (New-TimeSpan -Hours 12 -Minutes 30)
$gatilhoRapida.Repetition = $repeticao.Repetition
Register-ScheduledTask -TaskName 'Monitor Prefeito - Coleta rápida' -Action $acaoRapida `
    -Trigger $gatilhoRapida -Principal $principal -Settings $config `
    -Description 'Coleta rapida (mes atual e anterior) de despesas da Prefeitura a cada 30 min' -Force | Out-Null

# Coleta completa: 05:30 todos os dias.
$acaoCompleta = New-ScheduledTaskAction -Execute $batAspas -Argument '--completo' -WorkingDirectory $pasta
$gatilhoCompleta = New-ScheduledTaskTrigger -Daily -At '05:30'
Register-ScheduledTask -TaskName 'Monitor Prefeito - Coleta completa' -Action $acaoCompleta `
    -Trigger $gatilhoCompleta -Principal $principal -Settings $config `
    -Description 'Coleta completa (todos os meses do exercicio) e QDD, uma vez por dia' -Force | Out-Null

Write-Host "Tarefas registradas para ${usuario}:"
Write-Host "  Coleta rapida   - a cada 30 min, 06:30 a 19:00"
Write-Host "  Coleta completa - diaria as 05:30"

