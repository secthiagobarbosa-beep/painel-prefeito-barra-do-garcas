"""Testa se o portal aceita requisições deste computador/servidor (ex.: runners do GitHub).

Faz uma chamada à API (relatório unidade_gestora, o menor) e um GET no formulário do QDD.
Imprime status HTTP e latência. Código 0 se ambos responderam; 1 se algum falhou.
"""
import sys
import time
import urllib.error
import urllib.request

from monitor_prefeito import api, qdd_rede

URL_UNIDADE_GESTORA = api.URL_API.replace("despesas_v1", "unidade_gestora")
BLOQUEIO = (401, 403, 429)
TIMEOUT_S = 60


def status_aceitavel(status: int) -> bool:
    """O portal respondeu e não nos bloqueou (4xx de formato do pedido ainda prova acesso)."""
    return status not in BLOQUEIO and status < 500


def _medir(pedido: urllib.request.Request):
    inicio = time.monotonic()
    try:
        with urllib.request.urlopen(pedido, timeout=TIMEOUT_S) as resposta:  # noqa: S310 (https fixo)
            status = resposta.status
            resposta.read(1024)
    except urllib.error.HTTPError as erro:
        status = erro.code
    return status, time.monotonic() - inicio


def testar(nome: str, pedido: urllib.request.Request) -> bool:
    try:
        status, segundos = _medir(pedido)
    except (urllib.error.URLError, OSError, TimeoutError) as erro:
        print(f"[FALHA] {nome}: {erro}")
        return False
    bom = status_aceitavel(status)
    print(f"[{'OK' if bom else 'FALHA'}] {nome}: HTTP {status} em {segundos:.2f}s")
    return bom


def main() -> int:
    api_ok = testar("API unidade_gestora", urllib.request.Request(
        URL_UNIDADE_GESTORA, data=b"{}", method="POST",
        headers={"Content-Type": "application/json", "User-Agent": api.USER_AGENT}))
    qdd_ok = testar("Formulário QDD (GET)", urllib.request.Request(
        qdd_rede.URL_FORMULARIO, headers={"User-Agent": qdd_rede.AGENTE}))
    return 0 if api_ok and qdd_ok else 1


if __name__ == "__main__":
    sys.exit(main())
