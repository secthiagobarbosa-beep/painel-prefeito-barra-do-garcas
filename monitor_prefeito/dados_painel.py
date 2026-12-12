"""build_dados: monta o objeto JSON do CONTRATO_DADOS.md a partir do banco (função pura de
leitura: não escreve nada)."""
from datetime import datetime

from . import movimentacoes as mov
from . import qdd_db, qdd_pdf, relogio, storage
from .nomes import limpar_nome, nome_curto

VERSAO = 1
TOP = 10
LIMITE_MOVIMENTACOES = 100
LIMITE_ATENCAO, LIMITE_CRITICO = 90.0, 98.0
IDADE_MAXIMA_H = 24
MESES_PT = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
            "setembro", "outubro", "novembro", "dezembro")


def _r(valor: float) -> float:
    return round(valor + 0.0, 2)


def _trio(vetor) -> dict:
    return {"empenhado": _r(vetor[0]), "liquidado": _r(vetor[1]), "pago": _r(vetor[2])}


def _somar(destino: list, linha) -> None:
    destino[0] += linha.empenhado
    destino[1] += linha.liquidado
    destino[2] += linha.pago


def _codigo_acao(acao: str) -> str:
    return acao.split(" - ", 1)[0].strip()


def agregar_despesas(linhas_por_mes: dict) -> dict:
    """{codigo_orgao: {'nome', 'total', 'meses', 'credores', 'acoes'}} somando por órgão
    (o mesmo órgão aparece sob várias funções)."""
    orgaos = {}
    for mes, linhas in linhas_por_mes.items():
        for l in linhas:
            o = orgaos.setdefault(l.orgao_codigo, {
                "nome": limpar_nome(l.orgao), "total": [0.0] * 3, "meses": {},
                "credores": {}, "acoes": {}})
            _somar(o["total"], l)
            _somar(o["meses"].setdefault(mes, [0.0] * 3), l)
            _somar(o["credores"].setdefault(l.credor, [0.0] * 3), l)
            acao = o["acoes"].setdefault(_codigo_acao(l.acao), {"nome": l.acao, "v": [0.0] * 3})
            _somar(acao["v"], l)
    return orgaos


def _meses_lista(por_mes: dict) -> list:
    return [{"mes": m, **_trio(por_mes.get(m, [0.0] * 3))} for m in range(1, 13)]


def _top_credores(credores: dict) -> list:
    ranking = sorted(credores.items(), key=lambda kv: (-kv[1][2], -kv[1][0], kv[0]))[:TOP]
    return [{"nome": nome, **_trio(v)} for nome, v in ranking]


def _top_acoes(acoes: dict, qdd_acoes: dict) -> list:
    ranking = sorted(acoes.items(), key=lambda kv: (-kv[1]["v"][0], kv[0]))[:TOP]
    saida = []
    for codigo, a in ranking:
        dotacao = qdd_acoes.get(codigo)
        saida.append({"nome": a["nome"], **_trio(a["v"]),
                      "autorizado": _r(dotacao["autorizado"]) if dotacao else None,
                      "saldo_dotacao": _r(dotacao["saldo"]) if dotacao else None})
    return saida


def _pct(parte: float, total: float):
    return round(parte / total * 100, 1) if total else None


def _secretaria(codigo, despesa, qdd_org, hoje_mov) -> dict:
    nome = despesa["nome"] if despesa else limpar_nome(qdd_org["nome"])
    zero = [0.0] * 3
    total = despesa["total"] if despesa else zero
    autorizado = qdd_org["autorizado"] if qdd_org else None
    return {
        "codigo": codigo, "nome": nome, "nome_curto": nome_curto(nome), **_trio(total),
        "autorizado": _r(autorizado) if qdd_org else None,
        "saldo_dotacao": _r(qdd_org["saldo"]) if qdd_org else None,
        "pct_dotacao_usada": _pct(qdd_org["realizado"], autorizado) if qdd_org else None,
        "hoje": mov.somar_por_tipo(hoje_mov),
        "meses": _meses_lista(despesa["meses"] if despesa else {}),
        "maiores_credores": _top_credores(despesa["credores"]) if despesa else [],
        "acoes": _top_acoes(despesa["acoes"] if despesa else {},
                            qdd_org["acoes"] if qdd_org else {}),
    }


def _carregar_qdd(conexao, exercicio: int):
    """(agregado por órgão, 'mês/ano' ou None) do QDD mais recente do exercício."""
    snapshot = qdd_db.ultimo_snapshot_geral(conexao, exercicio)
    if snapshot is None:
        return {}, None
    linhas = qdd_db.linhas_da_coleta(conexao, snapshot["id"])
    return qdd_pdf.agregar_por_orgao(linhas), f"{MESES_PT[snapshot['mes'] - 1]}/{snapshot['exercicio']}"


def _alertas(secretarias: list) -> list:
    alertas = []
    for s in secretarias:
        pct = s["pct_dotacao_usada"]
        if pct is None or pct < LIMITE_ATENCAO:
            continue
        nivel = "critico" if pct >= LIMITE_CRITICO else "atencao"
        texto = f"Já usou {pct:.1f}% da dotação autorizada".replace(".", ",")
        alertas.append({"secretaria_codigo": s["codigo"], "secretaria": s["nome_curto"],
                        "nivel": nivel, "texto": texto})
    alertas.sort(key=lambda a: (a["nivel"] != "critico", a["secretaria_codigo"]))
    return alertas


def _status(conexao, exercicio: int, agora: datetime, portal_em) -> dict:
    ultimo = agora.month if exercicio == agora.year else 12
    registros = conexao.execute("""
        SELECT mes, status, conferido FROM (
            SELECT mes, status, ROW_NUMBER() OVER (PARTITION BY mes ORDER BY id DESC) AS ordem,
                   MAX(status IN ('ok','confirmado')) OVER (PARTITION BY mes) AS conferido
            FROM coletas WHERE exercicio=?
        ) WHERE ordem=1
    """, (exercicio,))
    historico = {r["mes"]: r for r in registros}
    faltantes, falhas = [], []
    for mes in range(1, ultimo + 1):
        if mes not in historico or not historico[mes]["conferido"]:
            faltantes.append(mes)
        elif historico[mes]["status"] == "erro":
            falhas.append(mes)

    def nomes(meses):
        if len(meses) > 3:  # aviso curto: cabe em uma linha na TV
            return f"{len(meses)} meses"
        lista = [MESES_PT[m - 1] for m in meses]
        return ", ".join(lista[:-1]) + " e " + lista[-1] if len(lista) > 1 else lista[0]

    mensagens = []
    if falhas:
        mensagens.append(f"Não foi possível conferir {nomes(falhas)} na última tentativa. "
                         "Valores da última conferência.")
    if faltantes:
        mensagens.append(f"Ainda faltam os dados de {nomes(faltantes)}. O total está incompleto.")
    if portal_em:
        idade_h = (agora - datetime.fromisoformat(portal_em)).total_seconds() / 3600
        if idade_h > IDADE_MAXIMA_H:
            mensagens.append(f"Dados desatualizados há {idade_h:.0f} horas.")
    return {"ok": not mensagens, "mensagem": " ".join(mensagens), "info": "",
            "meses_pendentes": sorted(faltantes + falhas)}


def _linhas_por_mes(conexao, exercicio: int) -> dict:
    return {s["mes"]: storage.linhas_da_coleta(conexao, s["id"])
            for s in storage.snapshots_atuais(conexao) if s["exercicio"] == exercicio}


def _totais(secretarias: list, qdd_posicao) -> dict:
    soma = [sum(s[c] for s in secretarias) for c in ("empenhado", "liquidado", "pago")]
    com_qdd = [s for s in secretarias if s["autorizado"] is not None]
    return {
        "empenhado": _r(soma[0]), "liquidado": _r(soma[1]), "pago": _r(soma[2]),
        "autorizado": _r(sum(s["autorizado"] for s in com_qdd)) if com_qdd else None,
        "saldo_dotacao": _r(sum(s["saldo_dotacao"] for s in com_qdd)) if com_qdd else None,
        "pct_pago_sobre_empenhado": round(soma[2] / soma[0] * 100, 1) if soma[0] > 0 else 0.0,
        "qdd_posicao": qdd_posicao,
    }


def _tem_dados(conexao, exercicio: int) -> bool:
    return conexao.execute(
        "SELECT 1 FROM coletas WHERE exercicio=? AND status=? AND n_linhas>0 LIMIT 1",
        (exercicio, storage.STATUS_OK)).fetchone() is not None


def build_dados(conexao, exercicio: int, agora: datetime = None) -> dict:
    """Objeto JSON do contrato (ver CONTRATO_DADOS.md). `agora` injetável para testes.
    Se o exercício ainda não tem dados (virada de ano) mas o anterior tem, mostra o anterior
    e avisa em status.info."""
    if not _tem_dados(conexao, exercicio) and _tem_dados(conexao, exercicio - 1):
        dados = _montar(conexao, exercicio - 1, agora or relogio.agora())
        dados["status"] = {**dados["status"], "info": (
            f"Mostrando {exercicio - 1} — os dados de {exercicio} ainda não foram "
            "publicados no portal")}
        return dados
    return _montar(conexao, exercicio, agora or relogio.agora())


def _montar(conexao, exercicio: int, agora: datetime) -> dict:
    hoje_iso = agora.strftime("%Y-%m-%dT%H:%M:%S")
    despesas = agregar_despesas(_linhas_por_mes(conexao, exercicio))
    qdd_orgaos, qdd_posicao = _carregar_qdd(conexao, exercicio)
    snapshots = storage.snapshots_do_exercicio(conexao, exercicio)
    movimentos = mov.coletar_movimentacoes(conexao, exercicio, hoje_iso, LIMITE_MOVIMENTACOES,
                                           storage.linhas_da_coleta, snapshots)
    portal_em = storage.ultima_coleta_bem_sucedida(conexao, exercicio)
    # O resumo do dia vale para a última conferência: sem coleta hoje, não afirma "nada novo".
    dia = min(hoje_iso[:10], portal_em[:10]) if portal_em else hoje_iso[:10]
    de_hoje = [m for m in movimentos if m["quando"][:10] == dia]
    secretarias = [_secretaria(c, despesas.get(c), qdd_orgaos.get(c),
                               [m for m in de_hoje if m["secretaria_codigo"] == c])
                   for c in sorted(set(despesas) | set(qdd_orgaos))]
    secretarias.sort(key=lambda s: (-s["empenhado"], s["codigo"]))
    por_mes = [[0.0] * 3 for _ in range(12)]
    for d in despesas.values():
        for mes, v in d["meses"].items():
            for i in range(3):
                por_mes[mes - 1][i] += v[i]
    return {
        "versao": VERSAO, "gerado_em": hoje_iso,
        "dados_do_portal_em": mov.iso(portal_em) if portal_em else None,
        "exercicio": exercicio,
        "mes_atual": agora.month if exercicio == agora.year else 12,
        "status": _status(conexao, exercicio, agora, portal_em),
        "totais": _totais(secretarias, qdd_posicao),
        "hoje": {"data": dia, **mov.somar_por_tipo(de_hoje), "n_movimentos": len(de_hoje)},
        "meses": [{"mes": i + 1, **_trio(v)} for i, v in enumerate(por_mes)],
        "secretarias": secretarias,
        "movimentacoes": movimentos[:LIMITE_MOVIMENTACOES],
        "alertas": _alertas(secretarias),
    }
