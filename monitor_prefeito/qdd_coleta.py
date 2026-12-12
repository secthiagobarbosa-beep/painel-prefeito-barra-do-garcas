"""Coleta do QDD (Anexo 11, todos os órgãos): baixa, valida e grava — isolada da coleta de
despesas (qualquer falha aqui não pode derrubar a coleta principal)."""
import logging
import sqlite3
from datetime import datetime, timedelta

from . import api, diff, qdd_db, qdd_pdf, qdd_rede

log = logging.getLogger("monitor")
ORGAO_INICIAL, ORGAO_FINAL = "01", "99"
ERROS_QDD = (qdd_rede.ErroQdd, OSError, ValueError, sqlite3.Error)


def precisa_coletar(conexao, hoje: datetime, validade_horas: float, exercicio=None) -> bool:
    """True se a última tentativa do QDD (inclusive com erro) é mais velha que `validade_horas`."""
    ultima = qdd_db.ultima_verificacao(conexao, exercicio)
    return ultima is None or hoje - ultima >= timedelta(hours=validade_horas)


def periodo_qdd(exercicio: int, hoje: datetime) -> int:
    """Mês do relatório acumulado: o mês corrente (ou dezembro de exercícios encerrados)."""
    return hoje.month if exercicio == hoje.year else 12


def _validar(conexao, resultado: dict, exercicio: int, mes: int) -> None:
    if (resultado["exercicio"], resultado["mes"]) != (exercicio, mes):
        raise qdd_rede.ErroQdd(
            f"o PDF é de {resultado['mes']}/{resultado['exercicio']}, não de {mes}/{exercicio}")
    if not resultado["linhas"]:
        raise qdd_rede.ErroQdd("PDF sem dotações")
    if resultado["avisos"]:
        raise qdd_rede.ErroQdd(f"resposta suspeita ({len(resultado['avisos'])} aviso(s) de "
                               "validação); snapshot anterior mantido")
    anterior = qdd_db.ultimo_snapshot(conexao, exercicio, mes)
    if anterior is None:
        return
    antes = {l["orgao_codigo"] for l in qdd_db.linhas_da_coleta(conexao, anterior["id"])}
    agora = {l["orgao_codigo"] for l in resultado["linhas"]}
    if len(agora) < len(antes):  # o total de um órgão não desaparece legitimamente
        raise qdd_rede.ErroQdd(f"resposta parcial ({len(agora)} órgãos; antes {len(antes)})")


def coletar_qdd(conexao, config: dict, exercicio: int, mes: int, agora: str,
                baixar=qdd_rede.baixar_anexo11, pdf: bytes = None):
    """Devolve ('primeira'|'alterado'|'inalterado', avisos); levanta ErroQdd se a resposta
    não deve virar snapshot. `pdf` permite importar um arquivo local (testes/offline)."""
    if pdf is None:
        prazo = config.get("prazo")
        opcoes = {"prazo": prazo} if baixar is qdd_rede.baixar_anexo11 else {}
        pdf = api.consultar_no_prazo(
            prazo, baixar, exercicio, mes, ORGAO_INICIAL, ORGAO_FINAL,
            pausa=float(config.get("pausa_entre_chamadas_s", 3)),
            timeout=float(config.get("timeout_s", 180)),
            tentativas=int(config.get("tentativas", 3)), **opcoes)
    resultado = qdd_pdf.analisar_anexo11(pdf)
    diff.registrar_avisos(log, "QDD", mes, exercicio, resultado["avisos"])
    _validar(conexao, resultado, exercicio, mes)
    mensagem = f"{len(resultado['avisos'])} aviso(s) de validação" if resultado["avisos"] else ""
    situacao, _ = qdd_db.registrar_coleta(conexao, agora, exercicio, mes, resultado["linhas"],
                                          mensagem)
    n_orgaos = len({l["orgao_codigo"] for l in resultado["linhas"]})
    log.info("QDD %02d/%d: %s (%d dotações, %d órgãos)", mes, exercicio, situacao,
             len(resultado["linhas"]), n_orgaos)
    return situacao, resultado["avisos"]


def coletar_qdd_seguro(conexao, config: dict, exercicio: int, hoje: datetime,
                       baixar=qdd_rede.baixar_anexo11) -> bool:
    """Coleta o QDD sem nunca propagar exceção. Devolve True se falhou."""
    mes, agora = periodo_qdd(exercicio, hoje), hoje.strftime("%Y-%m-%d %H:%M:%S")
    try:
        coletar_qdd(conexao, config, exercicio, mes, agora, baixar)
        return False
    except ERROS_QDD as erro:
        log.error("QDD %02d/%d: falha na coleta: %s", mes, exercicio, "falha" if diff.log_publico() else erro)
        log.warning("QDD mantido na versão anterior; nova tentativa em até %s h", "3")
        try:
            qdd_db.registrar_erro(conexao, agora, exercicio, mes, str(erro))
        except sqlite3.Error as erro_db:
            log.error("Não foi possível registrar a falha do QDD: %s", "falha" if diff.log_publico() else erro_db)
    except Exception as erro:  # noqa: BLE001 - o QDD nunca pode derrubar a coleta de despesas
        log.error("QDD: falha inesperada: %s", "falha" if diff.log_publico() else erro)
    return True
