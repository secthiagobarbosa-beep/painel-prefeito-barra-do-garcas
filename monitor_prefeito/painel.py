"""Geração do 'Painel do Prefeito.html': um único arquivo autocontido (HTML + CSS + JS + dados)."""
import json
import os
import re
import tempfile
import time
from datetime import datetime
from pathlib import Path

from .dados_painel import build_dados

META_NOINDEX = '<meta name="robots" content="noindex, nofollow">'
MARCADOR = "/*__DADOS__*/"
NOME_SAIDA = "Painel do Prefeito.html"
_LINK = re.compile(r"<link\b[^>]*>", re.IGNORECASE)
_SCRIPT = re.compile(r"<script\b([^>]*)>\s*</script>", re.IGNORECASE)
_ATRIBUTO = r"""\b{nome}\s*=\s*(?:"([^"]*)"|'([^']*)')"""


class ErroPainel(Exception):
    """Falha ao gerar o painel (ex.: modelo ausente)."""


def serializar_dados(dados: dict) -> str:
    """JSON seguro para embutir em <script>: todo '<' vira \\u003c (e separadores de linha)."""
    texto = json.dumps(dados, ensure_ascii=False, separators=(",", ":"))
    return (texto.replace("<", "\\u003c").replace("\u2028", "\\u2028")
            .replace("\u2029", "\\u2029"))


def _atributo(tag: str, nome: str):
    achou = re.search(_ATRIBUTO.format(nome=nome), tag, re.IGNORECASE)
    return (achou.group(1) if achou.group(1) is not None else achou.group(2)) if achou else None


def _ler_local(pasta: Path, referencia):
    """Conteúdo do arquivo local referenciado (dentro de `pasta`) ou None se não se aplica."""
    if not referencia or re.match(r"^([a-z][a-z0-9+.-]*:|//)", referencia, re.IGNORECASE):
        return None
    caminho = (pasta / referencia.split("?")[0].split("#")[0]).resolve()
    if not caminho.is_file() or pasta.resolve() not in caminho.parents:
        return None
    return caminho.read_text(encoding="utf-8")


def _inline_css(html: str, pasta: Path) -> str:
    def trocar(achado):
        tag = achado.group(0)
        if "stylesheet" not in (_atributo(tag, "rel") or "").lower():
            return tag
        css = _ler_local(pasta, _atributo(tag, "href"))
        return tag if css is None else "<style>\n" + css.replace("</style", "<\\/style") + "\n</style>"
    return _LINK.sub(trocar, html)


def _inline_js(html: str, pasta: Path) -> str:
    def trocar(achado):
        js = _ler_local(pasta, _atributo(achado.group(1), "src"))
        return achado.group(0) if js is None else "<script>\n" + js.replace("</script", "<\\/script") + "\n</script>"
    return _SCRIPT.sub(trocar, html)


def _inserir_noindex(html: str) -> str:
    """Coloca a meta robots logo após <head> (ou no início, se não houver)."""
    achou = re.search(r"<head\b[^>]*>", html, re.IGNORECASE)
    pos = achou.end() if achou else 0
    return html[:pos] + "\n" + META_NOINDEX + html[pos:]


def montar_html(template: str, dados: dict, pasta_painel: Path, noindex: bool = False) -> str:
    """Troca o marcador pelos dados e embute CSS/JS locais referenciados pelo modelo."""
    if MARCADOR not in template:
        raise ErroPainel(f"o modelo do painel não contém o marcador {MARCADOR}")
    html = template.replace(MARCADOR, serializar_dados(dados), 1)
    html = _inline_js(_inline_css(html, Path(pasta_painel)), Path(pasta_painel))
    return _inserir_noindex(html) if noindex else html


def escrever_atomico(destino: Path, texto: str, tentativas: int = 5) -> None:
    """Grava em arquivo temporário (mkstemp na mesma pasta) e troca com os.replace: o arquivo
    pode estar aberto no navegador, que recarrega sozinho, e nunca deve ver um arquivo pela
    metade. Repete se um sincronizador/antivírus segurar o arquivo por instantes."""
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    for numero in range(1, tentativas + 1):
        descritor, caminho_tmp = tempfile.mkstemp(dir=destino.parent, prefix=destino.name + ".",
                                                  suffix=".tmp")
        try:
            with os.fdopen(descritor, "w", encoding="utf-8", newline="\n") as arquivo:
                arquivo.write(texto)
            os.replace(caminho_tmp, destino)
            return
        except (PermissionError, FileNotFoundError):
            if os.path.exists(caminho_tmp):
                os.unlink(caminho_tmp)
            if numero == tentativas:
                raise
            time.sleep(0.5 * numero)
        except BaseException:
            if os.path.exists(caminho_tmp):
                os.unlink(caminho_tmp)
            raise


def gerar_painel(conexao, exercicio: int, raiz: Path, agora: datetime = None,
                 noindex: bool = False) -> Path:
    """Gera <raiz>/Painel do Prefeito.html e <raiz>/dados/dados_painel.json."""
    raiz = Path(raiz)
    modelo = raiz / "painel" / "template.html"
    if not modelo.is_file():
        raise ErroPainel(f"modelo do painel não encontrado: {modelo}")
    dados = build_dados(conexao, exercicio, agora)
    html = montar_html(modelo.read_text(encoding="utf-8"), dados, raiz / "painel", noindex)
    escrever_atomico(raiz / "dados" / "dados_painel.json",
                     json.dumps(dados, ensure_ascii=False, indent=1))
    destino = raiz / NOME_SAIDA
    escrever_atomico(destino, html)
    return destino
