"""Calcula a próxima coleta do disparo encadeado (horário de Brasília).

Horários: 05:30 = completa; 06:00 a 19:00, a cada 30 min = rápida.
Uso no GitHub Actions: python proximo_horario.py  ->  imprime "espera=SEGUNDOS" e "modo=..."
(formato de GITHUB_OUTPUT). Esperas acima de ESPERA_MAXIMA viram "modo=relogio": o relógio
dorme o máximo permitido e se redispara (um job do GitHub dura no máximo 6 h).
"""
from datetime import datetime, timedelta

from monitor_prefeito.relogio import agora

ESPERA_MAXIMA_S = 5 * 3600 + 30 * 60
HORA_COMPLETA = (5, 30)
PRIMEIRA_RAPIDA = (6, 0)
ULTIMA_RAPIDA = (19, 0)


def _horarios_do_dia(dia: datetime) -> list:
    base = dia.replace(hour=0, minute=0, second=0, microsecond=0)
    lista = [(base.replace(hour=HORA_COMPLETA[0], minute=HORA_COMPLETA[1]), "completo")]
    hora = base.replace(hour=PRIMEIRA_RAPIDA[0], minute=PRIMEIRA_RAPIDA[1])
    fim = base.replace(hour=ULTIMA_RAPIDA[0], minute=ULTIMA_RAPIDA[1])
    while hora <= fim:
        lista.append((hora, "rapido"))
        hora += timedelta(minutes=30)
    return lista


def proxima(momento: datetime, folga_s: int = 60):
    """(horário, modo) do próximo horário pelo menos `folga_s` segundos depois de `momento`."""
    limite = momento + timedelta(seconds=folga_s)
    for deslocamento in (0, 1):
        for horario, modo in _horarios_do_dia(momento + timedelta(days=deslocamento)):
            if horario >= limite:
                return horario, modo
    raise RuntimeError("nenhum horário encontrado")


def decidir(momento: datetime):
    """(espera_s, modo). modo 'relogio' = dormir ESPERA_MAXIMA_S e redisparar o relógio."""
    horario, modo = proxima(momento)
    espera = int((horario - momento).total_seconds())
    if espera > ESPERA_MAXIMA_S:
        return ESPERA_MAXIMA_S, "relogio"
    return espera, modo


if __name__ == "__main__":
    espera, modo = decidir(agora())
    print(f"espera={espera}")
    print(f"modo={modo}")
