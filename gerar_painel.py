"""Regenera o 'Painel do Prefeito.html' a partir do banco (sem coletar nada).

Uso: python gerar_painel.py [--exercicio 2026] [--noindex]
"""
import argparse
import sys
from pathlib import Path

from monitor_prefeito import painel, relogio, storage

RAIZ = Path(__file__).resolve().parent


def main(argv=None) -> int:
    analisador = argparse.ArgumentParser(description="Gera o Painel do Prefeito (HTML único).")
    analisador.add_argument("--exercicio", type=int, help="ano (padrão: ano atual)")
    analisador.add_argument("--noindex", action="store_true",
                            help="inclui <meta name=robots content=noindex> (publicação na web)")
    args = analisador.parse_args(argv)
    exercicio = args.exercicio or relogio.agora().year
    conexao = storage.abrir(RAIZ / "dados" / "monitor.db")
    try:
        destino = painel.gerar_painel(conexao, exercicio, RAIZ, noindex=args.noindex)
    except painel.ErroPainel as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 2
    finally:
        conexao.close()
    print(f"Painel gerado em {destino}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
