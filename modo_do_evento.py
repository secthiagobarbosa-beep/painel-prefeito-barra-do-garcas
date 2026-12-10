"""Decide o modo de execução do workflow a partir do evento do GitHub Actions.

Uso: python modo_do_evento.py --evento schedule --cron "30 8 * * *"
     python modo_do_evento.py --evento workflow_dispatch --entrada completo
Imprime: rapido | completo | teste_acesso
"""
import argparse
import sys

CRON_COMPLETO = "30 8 * * *"  # 05:30 em Brasília (UTC-3)
MODOS = ("rapido", "completo", "teste_acesso")


def decidir_modo(evento: str, cron: str = "", entrada: str = "") -> str:
    """Agendamento das 05:30 BRT é completo; os demais agendamentos são rápidos. No disparo
    manual vale a entrada (padrão rápido); valor desconhecido é erro."""
    if evento == "schedule":
        return "completo" if (cron or "").strip() == CRON_COMPLETO else "rapido"
    modo = (entrada or "").strip() or "rapido"
    if modo not in MODOS:
        raise ValueError(f"modo inválido: {modo!r} (use {', '.join(MODOS)})")
    return modo


def main(argv=None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--evento", required=True)
    analisador.add_argument("--cron", default="")
    analisador.add_argument("--entrada", default="")
    args = analisador.parse_args(argv)
    try:
        print(decidir_modo(args.evento, args.cron, args.entrada))
    except ValueError as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
