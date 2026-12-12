"""Coletor do Monitor Prefeito (despesas de todos os órgãos + QDD).

Uso: python coletar.py [--rapido | --completo] [--exercicio 2026] [--meses 10,11,12]
                       [--sem-qdd] [--sem-painel] [--noindex] [--sem-rede ARQUIVO.json]
  --rapido    mês atual + mês anterior (padrão; para execuções ao longo do dia)
  --completo  todos os meses do exercício (uma vez por dia)
Códigos de saída: 0 ok; 1 ok com falhas parciais; 2 falha total.
"""
import argparse
import json
import logging
import sqlite3
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

from monitor_prefeito import coleta, diff, painel, qdd_coleta, qdd_rede, relogio, storage

RAIZ = Path(__file__).resolve().parent
log = logging.getLogger("monitor")


def configurar_log(raiz: Path) -> None:
    (raiz / "logs").mkdir(exist_ok=True)
    formato = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S")
    arquivo = RotatingFileHandler(raiz / "logs" / "coletor.log", maxBytes=1_000_000,
                                  backupCount=5, encoding="utf-8")
    if diff.log_publico():
        # O leitor de PDF pode incluir trechos do arquivo inválido nos próprios avisos.
        logging.getLogger("pypdf").setLevel(logging.CRITICAL + 1)
    console = logging.StreamHandler(sys.stdout)
    for manipulador in (arquivo, console):
        manipulador.setFormatter(formato)
    raiz_log = logging.getLogger("monitor")
    raiz_log.setLevel(logging.INFO)
    raiz_log.handlers = [arquivo, console]


def carregar_config(raiz: Path) -> dict:
    with open(raiz / "config.json", encoding="utf-8") as arquivo:
        return json.load(arquivo)


def gerar_painel_seguro(conexao, exercicio: int, raiz: Path, noindex: bool = False) -> None:
    """Regenera o painel; falha só é registrada. Sem modelo em painel\\, não faz nada."""
    if not (raiz / "painel" / "template.html").is_file():
        log.info("Painel não gerado: modelo painel\\template.html ainda não existe")
        return
    try:
        log.info("Painel gerado em %s", painel.gerar_painel(conexao, exercicio, raiz, noindex=noindex))
    except Exception as erro:  # noqa: BLE001 - o painel nunca pode derrubar a coleta
        log.error("Falha ao gerar o painel: %s", "falha" if diff.log_publico() else erro)


def _modo(args) -> str:
    return coleta.MODO_COMPLETO if args.completo else coleta.MODO_RAPIDO


def executar(args, raiz: Path = RAIZ, hoje=None, baixar_qdd=qdd_rede.baixar_anexo11) -> int:
    config = carregar_config(raiz)
    hoje = hoje or relogio.agora()
    exercicio = args.exercicio or config.get("exercicio") or hoje.year
    modo = _modo(args)
    if modo == coleta.MODO_RAPIDO:
        config["prazo"] = time.monotonic() + 450
    periodos = coleta.resolver_meses(modo, args.meses, exercicio, hoje)
    agora = hoje.strftime("%Y-%m-%d %H:%M:%S")
    log.info("Início da coleta (%s): exercício %d, períodos %s", modo, exercicio,
             [f"{m:02d}/{e}" for e, m in periodos])

    conexao = storage.abrir(raiz / "dados" / "monitor.db")
    try:
        mudancas, ok, falhas = coleta.coletar_meses(conexao, config, periodos, agora,
                                                    args.sem_rede)
        sem_qdd = bool(args.sem_qdd or args.sem_rede)
        if coleta.deve_coletar_qdd(modo, conexao, config, hoje, sem_qdd, exercicio):
            if qdd_coleta.coletar_qdd_seguro(conexao, config, exercicio, hoje, baixar_qdd):
                log.warning("QDD indisponível nesta execução (despesas coletadas normalmente)")
        for anterior in coleta.exercicios_qdd_extra(exercicio, hoje):
            if not sem_qdd and qdd_coleta.precisa_coletar(conexao, hoje, 24, anterior):
                qdd_coleta.coletar_qdd_seguro(conexao, config, anterior, hoje, baixar_qdd)
        if mudancas:
            print(diff.resumo_texto(mudancas if diff.log_publico() else mudancas[:60]))
        resumo = f"{ok} mês(es) ok" + (f"; falha nos meses {falhas}" if falhas else "")
        storage.registrar_execucao(conexao, agora, modo, ok > 0 and not falhas,
                                   "" if ok and not falhas else
                                   f"Falha na coleta de despesas (meses {falhas}). Tentando novamente na próxima execução.")
        try:
            storage.compactar(conexao, agora)
        except Exception:
            log.warning("Não foi possível compactar o banco nesta execução.")
        if not args.sem_painel:
            gerar_painel_seguro(conexao, exercicio, raiz, getattr(args, "noindex", False))
    finally:
        conexao.close()
    log.info("Fim: %s", resumo)
    if periodos and not ok:
        return 2
    return 1 if falhas else 0


def main(argv=None) -> int:
    analisador = argparse.ArgumentParser(description="Coleta as despesas da Prefeitura no portal.")
    grupo = analisador.add_mutually_exclusive_group()
    grupo.add_argument("--rapido", action="store_true", help="mês atual e anterior (padrão)")
    grupo.add_argument("--completo", action="store_true", help="todos os meses do exercício")
    analisador.add_argument("--exercicio", type=int, help="ano (padrão: config.json ou ano atual)")
    analisador.add_argument("--meses", help="lista separada por vírgula, ex.: 10,11,12")
    analisador.add_argument("--sem-qdd", action="store_true", help="não coleta o QDD (dotações)")
    analisador.add_argument("--sem-painel", action="store_true", help="não regenera o painel")
    analisador.add_argument("--noindex", action="store_true",
                            help="painel com meta robots noindex (publicação na web)")
    analisador.add_argument("--sem-rede", metavar="ARQUIVO",
                            help="usa um arquivo JSON local em vez da API (testes)")
    args = analisador.parse_args(argv)
    configurar_log(RAIZ)
    try:
        return executar(args)
    except (ValueError, OSError, sqlite3.Error) as erro:
        log.error("Erro: %s", "falha" if diff.log_publico() else erro)
        return 2


if __name__ == "__main__":
    sys.exit(main())
