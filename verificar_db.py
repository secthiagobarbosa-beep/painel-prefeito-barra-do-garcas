"""Confere se um arquivo é um banco SQLite íntegro (usado antes de salvar na branch 'dados').

Uso: python verificar_db.py dados/monitor.db   (código 0 = válido, 1 = inválido)
"""
import sqlite3
import sys
from pathlib import Path


def banco_valido(caminho) -> bool:
    caminho = Path(caminho)
    if not caminho.is_file() or caminho.stat().st_size == 0:
        return False
    try:
        conexao = sqlite3.connect(f"{caminho.resolve().as_uri()}?mode=ro", uri=True)
        try:
            integro = conexao.execute("PRAGMA quick_check").fetchone()[0] == "ok"
            tabelas = conexao.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
        finally:
            conexao.close()
    except sqlite3.Error:
        return False
    return integro and tabelas > 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("Uso: python verificar_db.py ARQUIVO.db", file=sys.stderr)
        return 2
    valido = banco_valido(argv[0])
    print("banco válido" if valido else "banco inválido ou ausente")
    return 0 if valido else 1


if __name__ == "__main__":
    sys.exit(main())
