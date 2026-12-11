"""Cifra/decifra o banco para a branch pública "dados" (AES-256-GCM, chave derivada da chave do painel).

Uso: python cripto_banco.py cifrar ENTRADA SAIDA
     python cripto_banco.py decifrar ENTRADA SAIDA
A chave vem da variável CHAVE_PAINEL ou de segredo/chave_painel.txt. A saída só é gravada se tudo
der certo (nunca fica um arquivo pela metade nem lixo no lugar do banco).
"""
import argparse
import os
import sys
from pathlib import Path

from monitor_prefeito import cripto

RAIZ = Path(__file__).resolve().parent


def _decifrar(bruto: bytes, chave: bytes) -> bytes:
    """Tenta a chave atual; se ela foi trocada (trocar-chave), tenta CHAVE_PAINEL_ANTERIOR."""
    try:
        return cripto.decifrar_banco(bruto, chave)
    except cripto.ErroCripto:
        anterior = os.environ.get(cripto.ENV_CHAVE_ANTERIOR, "").strip()
        if not anterior:
            raise
        print("Aviso: usando CHAVE_PAINEL_ANTERIOR para abrir o banco; ele será recifrado com a chave nova.",
              file=sys.stderr)
        return cripto.decifrar_banco(bruto, cripto.ler_chave_texto(anterior))


def main(argv=None) -> int:
    analisador = argparse.ArgumentParser(description="Cifra ou decifra o banco do painel.")
    analisador.add_argument("acao", choices=["cifrar", "decifrar"])
    analisador.add_argument("entrada", type=Path)
    analisador.add_argument("saida", type=Path)
    args = analisador.parse_args(argv)
    try:
        chave = cripto.carregar_chave(RAIZ)
        bruto = args.entrada.read_bytes()
        if args.acao == "decifrar":
            resultado = _decifrar(bruto, chave)
        else:
            resultado = cripto.cifrar_banco(bruto, chave)
        if args.acao == "cifrar":  # confere a volta antes de gravar
            if cripto.decifrar_banco(resultado, chave) != bruto:
                raise cripto.ErroCripto("A conferência da cifragem falhou.")
        cripto.gravar_bytes(args.saida, resultado)
    except cripto.ErroCripto as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 2
    except OSError as erro:
        print(f"Erro ao ler/gravar arquivo: {erro}", file=sys.stderr)
        return 2
    print(f"Pronto: {args.saida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
