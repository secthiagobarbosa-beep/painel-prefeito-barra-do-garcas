"""Movimentações (empenho, liquidação, pagamento, anulação) derivadas da diferença entre
snapshots consecutivos do mesmo mês, no nível de credor."""
from collections import OrderedDict

from . import diff
from .nomes import limpar_nome, nome_curto

TIPOS_POR_CAMPO = ("empenho", "liquidacao", "pagamento")
TOLERANCIA = 0.005


def _codigo(orgao: str) -> str:
    return orgao.split(" - ", 1)[0].strip()


def movimentacoes_do_par(mes: int, anteriores, novas, quando: str) -> list:
    """Compara dois conjuntos de linhas do mesmo mês. delta > 0 em empenhado/liquidado/pago
    vira empenho/liquidacao/pagamento; delta < 0 vira anulacao (valor positivo).
    Valores são somados por (órgão, credor, tipo, estágio). `quando` = ISO do snapshot mais novo."""
    acumulado = OrderedDict()
    for mudanca in diff.comparar(mes, anteriores, novas):
        for tipo, delta in zip(TIPOS_POR_CAMPO, mudanca.deltas):
            if abs(delta) <= TOLERANCIA:
                continue
            tipo_final = tipo if delta > 0 else "anulacao"
            chave = (mudanca.orgao, mudanca.credor, tipo_final, tipo)
            acumulado[chave] = acumulado.get(chave, 0.0) + abs(delta)
    return [{"quando": quando, "secretaria_codigo": _codigo(orgao),
             "secretaria": nome_curto(limpar_nome(orgao)), "credor": credor, "tipo": tipo,
             "estagio": estagio, "valor": round(valor, 2), "mes": mes}
            for (orgao, credor, tipo, estagio), valor in acumulado.items()]


def somar_por_tipo(movimentos) -> dict:
    """{'empenhado','liquidado','pago'} somando os tipos correspondentes (anulação não entra)."""
    soma = {"empenhado": 0.0, "liquidado": 0.0, "pago": 0.0}
    campo = {"empenho": "empenhado", "liquidacao": "liquidado", "pagamento": "pago"}
    for m in movimentos:
        if m["tipo"] in campo:
            soma[campo[m["tipo"]]] += m["valor"]
    return {k: round(v, 2) for k, v in soma.items()}


def iso(data_hora: str) -> str:
    """'2026-12-10 13:05:00' -> '2026-12-10T13:05:00'."""
    return data_hora.replace(" ", "T")


def coletar_movimentacoes(conexao, exercicio: int, hoje_iso: str, minimo: int,
                          linhas_da_coleta, snapshots) -> list:
    """Percorre os snapshots do exercício do mais novo ao mais antigo e deriva movimentações
    até reunir `minimo` e cobrir todo o dia de hoje. `snapshots`: linhas de coletas (ok),
    em ordem cronológica crescente; `linhas_da_coleta(conexao, id)` carrega as linhas."""
    por_mes = {}
    for s in snapshots:
        por_mes.setdefault(s["mes"], []).append(s)
    pares = []
    for lista in por_mes.values():
        pares += [(lista[i - 1], lista[i]) for i in range(1, len(lista))]
    pares.sort(key=lambda p: p[1]["id"], reverse=True)
    movimentos = []
    for anterior, novo in pares:
        if len(movimentos) >= minimo and iso(novo["data_hora"])[:10] < hoje_iso[:10]:
            break
        movimentos += movimentacoes_do_par(
            novo["mes"], linhas_da_coleta(conexao, anterior["id"]),
            linhas_da_coleta(conexao, novo["id"]), iso(novo["data_hora"]))
    movimentos.sort(key=lambda m: m["quando"], reverse=True)
    return movimentos
