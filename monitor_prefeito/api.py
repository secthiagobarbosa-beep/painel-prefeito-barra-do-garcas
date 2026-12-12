"""Cliente da API aberta de despesas do portal de transparência (Coplan)."""
import http.client
import json
import logging
import threading
import time
from concurrent.futures import Future
import urllib.error
import urllib.request

from . import diff

URL_API = "https://gp.srv.br/transparencia_barradogarcas/servlet/api_consulta?despesas_v1"
USER_AGENT = "monitor-despesas/1.0"
BASE_BACKOFF_S = 20.0  # o portal às vezes devolve 404 por alguns segundos; esperar 20 s e 40 s

registro = logging.getLogger("monitor.api")


class ErroApi(Exception):
    """Falha definitiva ao consultar a API (após todas as tentativas)."""


class PortalIndisponivel(ErroApi):
    """O portal está inacessível para esta execução."""


def tempo_disponivel(limite, prazo):
    if prazo is None:
        return limite
    restante = prazo - time.monotonic()
    if restante <= 0:
        raise TimeoutError("prazo da coleta rápida esgotado")
    return min(limite, restante)


def consultar_no_prazo(prazo, consultar, /, *args, **kwargs):
    """Limita a espera total, inclusive se o servidor transmite o corpo aos poucos."""
    if prazo is None:
        return consultar(*args, **kwargs)
    espera = tempo_disponivel(float("inf"), prazo)
    resultado = Future()

    def receber():
        try:
            resultado.set_result(consultar(*args, **kwargs))
        except Exception as erro:
            resultado.set_exception(erro)

    threading.Thread(target=receber, daemon=True).start()
    return resultado.result(timeout=espera)


def montar_corpo(config: dict, exercicio: int, mes: int) -> dict:
    corpo = {"unidade_gestora_id": config["unidade_gestora_id"],
             "exercicio": exercicio, "mes": mes}
    if config.get("orgao_codigo"):
        corpo["orgao_codigo"] = str(config["orgao_codigo"])
    return corpo


def _requisitar(corpo: dict, timeout_s: float) -> str:
    pedido = urllib.request.Request(
        URL_API, data=json.dumps(corpo).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT})
    with urllib.request.urlopen(pedido, timeout=timeout_s) as resposta:  # noqa: S310 (URL fixa https)
        return resposta.read().decode("utf-8")


def buscar_despesas(config: dict, exercicio: int, mes: int, requisitar=_requisitar,
                    dormir=time.sleep, validar=None):
    """Consulta um mês. Devolve (texto_bruto, lista_json). Levanta ErroApi se esgotar tentativas."""
    corpo = montar_corpo(config, exercicio, mes)
    tentativas = max(1, int(config.get("tentativas", 3)))
    ultimo_erro = None
    for numero in range(1, tentativas + 1):
        try:
            bruto = requisitar(corpo, tempo_disponivel(float(config.get("timeout_s", 120)),
                                                       config.get("prazo")))
            dados = json.loads(bruto)
            if not isinstance(dados, list):
                raise ValueError("a resposta não é uma lista JSON")
            return bruto, validar(dados) if validar else dados
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError,
                ValueError) as erro:
            indisponivel = isinstance(erro, (OSError, http.client.HTTPException))
            if isinstance(erro, urllib.error.HTTPError):
                indisponivel = 500 <= erro.code < 600
            if indisponivel and numero >= min(2, tentativas):
                raise PortalIndisponivel(f"portal indisponível após {numero} tentativa(s)") from erro
            ultimo_erro = erro
            registro.warning("Tentativa %d/%d falhou (%d/%02d): %s",
                             numero, tentativas, exercicio, mes, "falha" if diff.log_publico() else erro)
            if numero < tentativas:
                espera = BASE_BACKOFF_S * 2 ** (numero - 1)
                registro.info("Aguardando %.0fs antes de tentar novamente", espera)
                try:
                    dormir(tempo_disponivel(espera, config.get("prazo")))
                except TimeoutError as prazo:
                    raise PortalIndisponivel(str(prazo)) from prazo
    raise ErroApi(f"falha após {tentativas} tentativas: {ultimo_erro}")
