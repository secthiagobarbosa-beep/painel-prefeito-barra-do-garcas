"""Comparação entre dois snapshots no nível de credor."""
import os
from collections import Counter, OrderedDict
from dataclasses import dataclass

CAMPOS_VALOR = ("empenhado", "liquidado", "pago")
TOLERANCIA = 0.005


@dataclass(frozen=True)
class Mudanca:
    tipo: str  # "novo" | "alterado" | "removido"
    mes: int
    funcao: str
    orgao: str
    programa: str
    acao: str
    elemento: str
    credor: str
    antes: tuple   # (empenhado, liquidado, pago)
    depois: tuple

    @property
    def deltas(self) -> tuple:
        return tuple(round(d - a, 2) for a, d in zip(self.antes, self.depois))


def _chave(linha):
    # Função e órgão entram na chave: o mesmo programa|ação e o mesmo credor existem em
    # funções e órgãos distintos.
    return (linha.funcao, linha.orgao, linha.programa, linha.acao, linha.elemento, linha.credor)


def _agrupar(linhas) -> "OrderedDict":
    grupos = OrderedDict()
    for l in linhas:
        atual = grupos.get(_chave(l), (0.0, 0.0, 0.0))
        grupos[_chave(l)] = tuple(a + getattr(l, c) for a, c in zip(atual, CAMPOS_VALOR))
    return grupos


def comparar(mes: int, anteriores, novas) -> list:
    """Lista de Mudanca (novos, alterados, removidos) entre dois conjuntos de linhas."""
    antes, depois = _agrupar(anteriores), _agrupar(novas)
    zero = (0.0, 0.0, 0.0)
    mudancas = []

    def criar(tipo, chave, a, d):
        return Mudanca(tipo, mes, *chave, tuple(round(x, 2) for x in a),
                       tuple(round(x, 2) for x in d))

    for chave, valores in depois.items():
        if chave not in antes:
            mudancas.append(criar("novo", chave, zero, valores))
        elif any(abs(a - d) > TOLERANCIA for a, d in zip(antes[chave], valores)):
            mudancas.append(criar("alterado", chave, antes[chave], valores))
    for chave, valores in antes.items():
        if chave not in depois:
            mudancas.append(criar("removido", chave, valores, zero))
    return mudancas


def _fmt(valor: float) -> str:
    return f"{valor:+,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def log_publico():
    return os.environ.get("GITHUB_ACTIONS") == "true"


def registrar_avisos(log, origem, mes, exercicio, avisos):
    if avisos and log_publico():
        log.warning("%s %02d/%d: %d aviso(s)", origem, mes, exercicio, len(avisos))
    else:
        for aviso in avisos:
            log.warning("%s %02d/%d: %s", origem, mes, exercicio, aviso)


def resumo_texto(mudancas) -> str:
    """Resumo legível para o terminal/log."""
    if not mudancas:
        return "Nenhuma alteração."
    if log_publico():
        contagens = Counter(m.mes for m in mudancas)
        return "\n".join(f"Mês {mes:02d}: {n} mudança(s)" for mes, n in sorted(contagens.items()))
    linhas = []
    for tipo, rotulo in (("novo", "NOVOS"), ("alterado", "ALTERADOS"), ("removido", "REMOVIDOS")):
        grupo = [m for m in mudancas if m.tipo == tipo]
        if not grupo:
            continue
        linhas.append(f"{rotulo} ({len(grupo)}):")
        for m in grupo:
            e, l, p = m.deltas
            linhas.append(
                f"  mês {m.mes:02d} | {m.orgao[:2]} {m.programa[:4]}/{m.acao[:4]}/{m.elemento[:10]} | "
                f"{m.credor[:40]} | emp {_fmt(e)} | liq {_fmt(l)} | pago {_fmt(p)}")
    return "\n".join(linhas)
