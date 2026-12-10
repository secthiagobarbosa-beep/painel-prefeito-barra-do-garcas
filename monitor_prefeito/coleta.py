"""Coleta de despesas de todos os órgãos (unidade gestora 1) — modos rápido e completo."""
import http.client
import json
import logging
import sqlite3
import time
from datetime import datetime
from pathlib import Path

from . import api, diff, parser, qdd_coleta, storage

log = logging.getLogger("monitor")
MODO_RAPIDO, MODO_COMPLETO = "rapido", "completo"


class ErroColeta(Exception):
    """Resposta recebida mas rejeitada (não deve virar snapshot)."""


ERROS_MES = (api.ErroApi, ErroColeta, OSError, ValueError, sqlite3.Error, http.client.HTTPException)


DIA_LIMITE_VIRADA = 15


def resolver_meses(modo: str, texto, exercicio: int, hoje: datetime) -> list:
    """Pares (exercício, mês) a coletar. --meses explícito vale só para o exercício dado.
    Rápido = mês atual + anterior; completo = janeiro até o atual. Virada de ano (só no ano
    corrente): rápido de 1 a 15/jan inclui (ano-1, 12); completo em janeiro inclui (ano-1, 11 e 12)."""
    if texto:
        meses = sorted({int(p) for p in texto.split(",") if p.strip()})
        invalidos = [m for m in meses if not 1 <= m <= 12]
        if invalidos:
            raise ValueError(f"meses inválidos: {invalidos} (use valores de 1 a 12)")
        return [(exercicio, m) for m in meses]
    if exercicio > hoje.year:
        raise ValueError(f"exercício {exercicio} é futuro")
    ultimo = hoje.month if exercicio == hoje.year else 12
    if modo == MODO_COMPLETO:
        meses = list(range(1, ultimo + 1))
    else:
        meses = [m for m in (ultimo - 1, ultimo) if m >= 1]
    pares = [(exercicio, m) for m in meses]
    if exercicio == hoje.year and hoje.month == 1:
        if modo == MODO_COMPLETO:
            pares = [(exercicio - 1, 11), (exercicio - 1, 12)] + pares
        elif hoje.day <= DIA_LIMITE_VIRADA:
            pares = [(exercicio - 1, 12)] + pares
    return pares


def _ler_resposta(sem_rede, config, exercicio, mes):
    if sem_rede:
        bruto = Path(sem_rede).read_text(encoding="utf-8")
        return bruto, json.loads(bruto)
    return api.buscar_despesas(config, exercicio, mes)


def _validar_resposta(resultado, linhas, antigas) -> None:
    """Rejeita resposta vazia ou com avisos quando o snapshot anterior tinha dados. Se o
    anterior era uma observação vazia, qualquer resposta é aceita."""
    if not antigas:
        return
    if not linhas or resultado.avisos:
        motivo = ("resposta sem linhas" if not linhas
                  else f"{len(resultado.avisos)} aviso(s) de interpretação")
        raise ErroColeta(f"resposta suspeita ({motivo}); snapshot anterior mantido como base")


def coletar_mes(conexao, config, exercicio, mes, agora, sem_rede=None):
    """Devolve ('alterado'|'inalterado'|'primeira'|'vazio', lista de mudanças).
    Um mês observado vazio vira snapshot ok com 0 linhas: quando chegam dados, o diff é contra
    o conjunto vazio (viram movimentações). Só o mês nunca observado é linha de base silenciosa."""
    bruto, dados = _ler_resposta(sem_rede, config, exercicio, mes)
    resultado = parser.interpretar(dados)
    for aviso in resultado.avisos:
        log.warning("Mês %02d/%d: %s", mes, exercicio, aviso)
    linhas = parser.consolidar_linhas(resultado.linhas)
    anterior = storage.ultimo_snapshot(conexao, exercicio, mes)
    antigas = storage.linhas_da_coleta(conexao, anterior["id"]) if anterior else []
    _validar_resposta(resultado, linhas, antigas)
    _validar_cobertura(linhas, antigas)
    if anterior is not None and anterior["hash_conteudo"] == storage.calcular_hash(linhas):
        log.info("Mês %02d/%d: sem alteração", mes, exercicio)
        storage.registrar_confirmacao(conexao, agora, exercicio, mes, anterior["hash_conteudo"])
        return "inalterado", []
    mensagem = (f"{len(resultado.avisos)} aviso(s) de interpretação" if resultado.avisos
                else ("vazio" if not linhas else ""))
    storage.registrar_snapshot(conexao, agora, exercicio, mes, linhas, bruto, mensagem)
    if not linhas:
        log.info("Mês %02d/%d: sem movimento (observação vazia registrada)", mes, exercicio)
        return "vazio", []
    if anterior is None:
        log.info("Mês %02d/%d: primeira coleta salva (%d linhas)", mes, exercicio, len(linhas))
        return "primeira", []
    mudancas = diff.comparar(mes, antigas, linhas)
    log.info("Mês %02d/%d: ALTERADO (%d mudanças em credores)", mes, exercicio, len(mudancas))
    return "alterado", mudancas


def _validar_cobertura(linhas, antigas) -> None:
    """Rejeita resposta com menos órgãos que o snapshot anterior (total de órgão não some)."""
    antes = {l.orgao_codigo for l in antigas}
    agora = {l.orgao_codigo for l in linhas}
    if len(agora) < len(antes):
        raise ErroColeta(f"resposta parcial ({len(agora)} órgãos; antes {len(antes)})")


def coletar_meses(conexao, config, periodos, agora, sem_rede=None):
    """Coleta cada (exercício, mês) isoladamente. Devolve (mudanças, meses_ok, meses_com_falha)."""
    mudancas, falhas, ok = [], [], 0
    for posicao, (exercicio, mes) in enumerate(periodos):
        if posicao and not sem_rede:
            time.sleep(float(config.get("pausa_entre_chamadas_s", 3)))
        try:
            _, novas = coletar_mes(conexao, config, exercicio, mes, agora, sem_rede)
            mudancas += novas
            ok += 1
        except ERROS_MES as erro:
            log.error("Mês %02d/%d: falha na coleta: %s", mes, exercicio, erro)
            falhas.append(f"{mes:02d}/{exercicio}")
            try:
                storage.registrar_erro(conexao, agora, exercicio, mes, str(erro))
            except sqlite3.Error as erro_db:
                log.error("Não foi possível registrar a falha no banco: %s", erro_db)
    return mudancas, ok, falhas


def deve_coletar_qdd(modo: str, conexao, config: dict, hoje: datetime, explicito: bool,
                     exercicio=None) -> bool:
    if explicito:
        return False
    if modo == MODO_COMPLETO:
        return True
    return qdd_coleta.precisa_coletar(conexao, hoje, float(config.get("qdd_validade_horas", 3)),
                                      exercicio)


def exercicios_qdd_extra(exercicio: int, hoje: datetime) -> list:
    """Virada de ano: de 1 a 15/jan o QDD de dezembro do ano anterior também é atualizado."""
    if exercicio == hoje.year and hoje.month == 1 and hoje.day <= DIA_LIMITE_VIRADA:
        return [exercicio - 1]
    return []
