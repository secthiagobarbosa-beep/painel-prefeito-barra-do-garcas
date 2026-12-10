# Remove as tarefas agendadas do Monitor Prefeito.
foreach ($nome in @('Monitor Prefeito - Coleta rápida', 'Monitor Prefeito - Coleta completa')) {
    if (Get-ScheduledTask -TaskName $nome -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $nome -Confirm:$false
        Write-Host "Tarefa '$nome' removida."
    } else {
        Write-Host "Tarefa '$nome' nao encontrada."
    }
}
