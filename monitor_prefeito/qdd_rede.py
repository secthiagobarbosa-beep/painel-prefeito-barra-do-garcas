"""QDD (Anexo 11 da Lei 4.320): download do PDF no portal da transparência.

O portal é uma aplicação GeneXus pública (sem login). Este módulo reproduz o clique em
"Imprimir" do formulário "Comparativo da Despesa Autorizada com a Realizada" para um
intervalo de órgãos (ex.: 01 a 99 = todos). O relatório é acumulado "até o mês".
"""
import html
import http.client
import http.cookiejar
import json
import time
import urllib.error
import urllib.request
from urllib.parse import urljoin

from .api import tempo_disponivel

URL_FORMULARIO = ("https://gp.srv.br/contabil/barradogarcas//"
                  "rbalancete_mensal_tce_portal_transparencia?1")
RELATORIO_ANEXO_11 = 6
AGENTE = "Mozilla/5.0 (compatible; monitor-prefeito)"
TENTATIVAS_PADRAO = 3
PAUSA_PADRAO_S = 1.0
TIMEOUT_PADRAO_S = 180


class ErroQdd(Exception):
    """Falha ao obter, interpretar ou gravar o QDD."""


# --------------------------------------------------------------------------------------
# AES-128 (apenas cifrar um bloco em CBC) para reproduzir gx.sec.encrypt do JavaScript:
# o portal exige que o nome do evento ("gxfullajaxEvt") vá cifrado na URL do POST.

def _xtime(a: int) -> int:
    a <<= 1
    return (a ^ 0x11B) & 0xFF if a & 0x100 else a


def _gf_mul(a: int, b: int) -> int:
    resultado = 0
    while b:
        if b & 1:
            resultado ^= a
        a, b = _xtime(a), b >> 1
    return resultado


def _criar_sbox() -> list:
    inverso = [0] * 256
    for i in range(1, 256):
        for j in range(1, 256):
            if _gf_mul(i, j) == 1:
                inverso[i] = j
                break
    sbox = []
    for x in range(256):
        b, r = inverso[x], inverso[x]
        for k in range(1, 5):
            r ^= ((b << k) | (b >> (8 - k))) & 0xFF
        sbox.append(r ^ 0x63)
    return sbox


_SBOX = _criar_sbox()


def _expandir_chave(chave: bytes) -> list:
    palavras, rcon = [list(chave[i:i + 4]) for i in range(0, 16, 4)], 1
    for i in range(4, 44):
        t = list(palavras[i - 1])
        if i % 4 == 0:
            t = [_SBOX[b] for b in t[1:] + t[:1]]
            t[0] ^= rcon
            rcon = _xtime(rcon)
        palavras.append([a ^ b for a, b in zip(palavras[i - 4], t)])
    return [sum(palavras[r * 4:r * 4 + 4], []) for r in range(11)]


def _misturar_coluna(a: list) -> list:
    x = _xtime
    return [x(a[0]) ^ x(a[1]) ^ a[1] ^ a[2] ^ a[3],
            a[0] ^ x(a[1]) ^ x(a[2]) ^ a[2] ^ a[3],
            a[0] ^ a[1] ^ x(a[2]) ^ x(a[3]) ^ a[3],
            x(a[0]) ^ a[0] ^ a[1] ^ a[2] ^ x(a[3])]


def _cifrar_bloco(bloco: bytes, chaves: list) -> bytes:
    s = [a ^ b for a, b in zip(bloco, chaves[0])]
    for rodada in range(1, 11):
        s = [_SBOX[b] for b in s]
        s = [s[(i + 4 * (i % 4)) % 16] for i in range(16)]
        if rodada < 10:
            s = sum((_misturar_coluna(s[c * 4:c * 4 + 4]) for c in range(4)), [])
        s = [a ^ b for a, b in zip(s, chaves[rodada])]
    return bytes(s)


def cifrar_gx(texto: str, chave_hex: str, iv_hex: str) -> str:
    """gx.sec.encrypt: AES-128 CBC, preenchimento com zeros, saída = hex(iv + cifrado)."""
    dados = texto.encode("latin-1")
    dados += b"\0" * (-len(dados) % 16)
    chaves, anterior = _expandir_chave(bytes.fromhex(chave_hex)), bytes.fromhex(iv_hex)
    saida = anterior
    for i in range(0, len(dados), 16):
        bloco = bytes(a ^ b for a, b in zip(dados[i:i + 16], anterior))
        anterior = _cifrar_bloco(bloco, chaves)
        saida += anterior
    return saida.hex()


def extrair_estado_gx(pagina: str) -> dict:
    """Lê o JSON do input oculto GXState do formulário."""
    inicio = pagina.find('name="GXState"')
    if inicio < 0:
        raise ErroQdd("formulário sem GXState (layout do portal mudou?)")
    comeco = pagina.find("value='", inicio)
    if comeco < 0:
        raise ErroQdd("GXState sem valor")
    comeco += len("value='")
    try:
        return json.loads(html.unescape(pagina[comeco:pagina.index("'", comeco)]))
    except (ValueError, json.JSONDecodeError) as erro:
        raise ErroQdd(f"GXState ilegível: {erro}") from erro


def _seletor(valor) -> dict:
    return {"s": str(valor), "v": []}


_HASHES_PARMS = ("vLICITACAO_TIPO_MODALIDADE", "vLICITACAO_MODALIDADE_ANO_FINAL",
                 "vLICITACAO_MODALIDADE_NUM_FINAL", "vLICITACAO_MODALIDADE_ANO_INICIAL",
                 "vLICITACAO_MODALIDADE_NUM_INICIAL")
_DATA_VAZIA = "    /  /   00:00:00"


def montar_parms(estado: dict, exercicio: int, mes: int, orgao_ini: str, orgao_fim: str) -> list:
    """Parâmetros posicionais do evento ENTER (botão Imprimir), na ordem de
    EvtParms.ENTER do JavaScript do formulário. Seletores enviam só o valor escolhido."""
    sessao = dict(estado.get("vSDT_SESSAO") or {})
    if not sessao:
        raise ErroQdd("GXState sem vSDT_SESSAO")
    sessao["exercicio"], sessao["exercicio_id"] = exercicio, exercicio - 2000
    s = _seletor
    return [
        exercicio, "", "", "", s(mes), mes, s(0), 0, s(0), 0, 0, 0, 0, 0, 0, 0, 0, 0,
        s(0), 0, "9999999999", "", "9999", "", "9999", "", "999", "", "99", "", "999", "", "99",
        "", s(0), 0, "", "9999999999999", "", s(1), 1, s(1), 1, 99999999, 0, "9999999999", "",
        "999999999999999", "", "99999", "", "9999", "", "999", "", "99", "", "999", "",
        orgao_fim, orgao_ini, _DATA_VAZIA, _DATA_VAZIA, sessao,
        s(RELATORIO_ANEXO_11), RELATORIO_ANEXO_11, False, False, True, False, "N",
        s(0), 1, s(0), 1, s(1), 1, s(0), 0, s(1), 0, 0, 0, {"s": "true", "v": []}, True, False,
    ]


def montar_corpo_evento(estado: dict, exercicio: int, mes: int, orgao_ini: str,
                        orgao_fim: str) -> dict:
    try:
        hashes = [{"hsh": estado[f"gxhash_{nome}"], "row": ""} for nome in _HASHES_PARMS]
    except KeyError as erro:
        raise ErroQdd(f"GXState sem {erro.args[0]}") from erro
    return {"MPage": False, "cmpCtx": "",
            "parms": montar_parms(estado, exercicio, mes, orgao_ini, orgao_fim), "hsh": hashes,
            "objClass": "rbalancete_mensal_tce_portal_transparencia", "pkgName": "",
            "events": ["ENTER"], "grids": {}}


def montar_url_evento(url_formulario: str, estado: dict, agora_ms: int) -> str:
    """URL do POST ajax: '?<evento cifrado>,<query original>,gx-no-cache=<ms>'."""
    base, _, consulta = url_formulario.partition("?")
    try:
        evento = cifrar_gx("gxfullajaxEvt", estado["GX_AJAX_KEY"], estado["GX_AJAX_IV"])
    except KeyError as erro:
        raise ErroQdd(f"GXState sem {erro.args[0]}") from erro
    return f"{base}?{evento},{consulta or '1'},gx-no-cache={agora_ms}"


def extrair_destino_pdf(resposta: str) -> str:
    """Caminho relativo (arcomparativo_despesa_auto_realizada?<parâmetro cifrado>)."""
    try:
        dados = json.loads(resposta)
    except json.JSONDecodeError as erro:
        raise ErroQdd(f"resposta do portal não é JSON: {resposta[:120]!r}") from erro
    for propriedades in dados.get("gxProps") or []:
        alvo = (propriedades.get("INNEWWINDOW1") or {}).get("Target")
        if alvo:
            return alvo
    mensagens = (dados.get("gxMessages") or {}).get("MAIN") or []
    detalhe = f": {mensagens}" if mensagens else ""
    raise ErroQdd(f"o portal não devolveu o endereço do relatório{detalhe}")


def _requisitar(abridor, pedido, timeout: float, tentativas: int, pausa: float, prazo=None) -> bytes:
    ultimo = None
    for tentativa in range(1, tentativas + 1):
        try:
            with abridor.open(pedido, timeout=tempo_disponivel(timeout, prazo)) as resposta:
                return resposta.read()
        except urllib.error.HTTPError as erro:
            ultimo = erro
            if erro.code != 404 and (erro.code < 500 or tentativa >= 2):
                break
        except (urllib.error.URLError, http.client.HTTPException, OSError) as erro:
            ultimo = erro
            if tentativa >= 2:
                break
        if tentativa < tentativas:
            time.sleep(tempo_disponivel(pausa * tentativa * 2, prazo))
    raise ErroQdd(f"falha de rede em {pedido.full_url.split('?')[0]}: {ultimo}")


def baixar_anexo11(exercicio: int, mes: int, orgao_ini: str = "01", orgao_fim: str = "99", *,
                   abridor=None,
                   pausa: float = PAUSA_PADRAO_S, timeout: float = TIMEOUT_PADRAO_S,
                   tentativas: int = TENTATIVAS_PADRAO, url_formulario: str = URL_FORMULARIO,
                   agora_ms=None, prazo=None) -> bytes:
    """Reproduz o clique em "Imprimir" e devolve os bytes do PDF (3 requisições)."""
    if not 1 <= mes <= 12:
        raise ErroQdd(f"mês inválido: {mes}")
    if abridor is None:
        abridor = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    cabecalho = {"User-Agent": AGENTE}

    pagina = _requisitar(abridor, urllib.request.Request(url_formulario, headers=cabecalho),
                         timeout, tentativas, pausa, prazo).decode("utf-8", "replace")
    estado = extrair_estado_gx(pagina)
    corpo = montar_corpo_evento(estado, exercicio, mes, str(orgao_ini), str(orgao_fim))
    ms = int(time.time() * 1000) if agora_ms is None else agora_ms
    pedido = urllib.request.Request(
        montar_url_evento(url_formulario, estado, ms),
        data=json.dumps(corpo, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
        method="POST",
        headers={**cabecalho, "Content-Type": "application/json", "GxAjaxRequest": "1",
                 "X-GXAUTH-TOKEN": estado.get("GX_AUTH_RBALANCETE_MENSAL_TCE_PORTAL_TRANSPARENCIA", ""),
                 "Referer": url_formulario})
    time.sleep(tempo_disponivel(pausa, prazo))
    destino = extrair_destino_pdf(
        _requisitar(abridor, pedido, timeout, tentativas, pausa, prazo).decode("utf-8", "replace"))
    time.sleep(tempo_disponivel(pausa, prazo))
    pdf = _requisitar(abridor, urllib.request.Request(
        urljoin(url_formulario, destino), headers=cabecalho), timeout, tentativas, pausa, prazo)
    if not pdf.startswith(b"%PDF"):
        raise ErroQdd("o endereço do relatório não devolveu um PDF")
    return pdf


# --------------------------------------------------------------------------------------
# 2. Leitura do PDF
