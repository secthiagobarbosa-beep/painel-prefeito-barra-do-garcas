"""Utilitários compartilhados pelos testes."""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from monitor_prefeito.parser import Linha  # noqa: E402


def carregar_fixture(nome):
    with open(FIXTURES / nome, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def linha(credor="A", emp=0.0, liq=0.0, pago=0.0, programa="0116 - P", acao="1120 - A",
          elemento="4490510000 - E", funcao="15 - URBANISMO", orgao="13 - SECRETARIA MUNICIPAL DE DESENVOLVIMENTO URBANO E SUSTENTÁVEL"):
    return Linha(funcao, orgao, programa, acao, elemento, credor, emp, liq, pago)
