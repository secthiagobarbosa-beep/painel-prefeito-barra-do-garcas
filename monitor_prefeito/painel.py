"""Geração do 'Painel do Prefeito.html': um único arquivo autocontido (HTML + CSS + JS + dados)."""
import base64
import hashlib
import html as html_lib
import json
import os
import re
import tempfile
import time
from datetime import datetime
from pathlib import Path

from . import cripto
from .dados_painel import build_dados

META_NOINDEX = '<meta name="robots" content="noindex, nofollow">'
MARCADOR = "/*__DADOS__*/"
NOME_SAIDA = "Painel do Prefeito.html"
MARCADOR_META = "<!--__META_PUBLICO__-->"
MARCADOR_LOGO = "__LOGO_TOPO__"
MARCADOR_SAIR = "__SAIR__"
MARCADOR_PERFIL = "__PERFIL__"
MARCADOR_VERSAO = "__VERSAO_APP__"
CAMPOS_DETALHE = ("meses", "maiores_credores", "acoes")  # detalhe por secretaria (só no perfil completo)
MARCADOR_USUARIOS = "/*__USUARIOS__*/"
MARCADOR_CIFRADO = "__PAINEL_CIFRADO__"
MODELO_LOGIN = "login.html"
ARQUIVO_LOGO = "img/logo_topo_recortado.webp"
TITULO = "Monitor Prefeito - Barra do Garças"
DESCRICAO = "Execução do orçamento da Prefeitura de Barra do Garças em tempo real."
OG_IMAGEM = "icones/og-1200x630.png"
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


def _url_absoluta(base, relativo: str) -> str:
    """Com base https (config.json 'url_publica') devolve a URL absoluta; senão o caminho relativo."""
    if isinstance(base, str) and base.strip().lower().startswith("https://"):
        return base.strip().rstrip("/") + "/" + relativo
    return relativo


def metas_publicas(url_publica=None) -> str:
    """Metadados de ícone, instalação (PWA) e miniatura de compartilhamento (WhatsApp/Open Graph)."""
    q = lambda s: html_lib.escape(s, quote=True)  # noqa: E731
    imagem = _url_absoluta(url_publica, OG_IMAGEM)
    linhas = [
        '<link rel="manifest" href="manifest.webmanifest">',
        '<link rel="icon" type="image/png" sizes="32x32" href="icones/favicon-32.png">',
        '<link rel="apple-touch-icon" href="icones/apple-touch-icon-180.png">',
        '<meta name="application-name" content="Monitor Prefeito">',
        '<meta name="apple-mobile-web-app-title" content="Monitor Prefeito">',
        '<meta name="apple-mobile-web-app-capable" content="yes">',
        '<meta name="mobile-web-app-capable" content="yes">',
        f'<meta name="description" content="{q(DESCRICAO)}">',
        '<meta property="og:type" content="website">',
        f'<meta property="og:title" content="{q(TITULO)}">',
        f'<meta property="og:description" content="{q(DESCRICAO)}">',
        '<meta property="og:locale" content="pt_BR">',
        f'<meta property="og:image" content="{q(imagem)}">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{q(TITULO)}">',
        f'<meta name="twitter:image" content="{q(imagem)}">',
    ]
    if isinstance(url_publica, str) and url_publica.strip().lower().startswith("https://"):
        linhas.insert(8, f'<meta property="og:url" content="{q(url_publica.strip())}">')
    return "\n".join(linhas)


def _logo_data_uri(pasta: Path) -> str:
    """Logo do topo como data URI (arquivo único); vazio se o arquivo não existir."""
    caminho = pasta / ARQUIVO_LOGO
    if not caminho.is_file():
        return ""
    return "data:image/webp;base64," + base64.b64encode(caminho.read_bytes()).decode("ascii")


def dados_do_perfil(dados: dict, perfil: str) -> dict:
    """Cópia dos dados para o perfil. No "tv" saem os detalhes de cada secretaria (credores,
    ações, série mensal): o arquivo cifrado desse perfil simplesmente não os contém."""
    if perfil != "tv":
        return dados
    saida = dict(dados)
    saida["secretarias"] = [{k: v for k, v in sec.items() if k not in CAMPOS_DETALHE}
                            for sec in dados.get("secretarias", [])]
    return saida


def montar_html(template: str, dados: dict, pasta_painel: Path, noindex: bool = False,
                url_publica=None, protegido: bool = False, perfil: str = "completo") -> str:
    """Troca o marcador pelos dados e embute CSS/JS/logo locais referenciados pelo modelo.
    `protegido` mostra o botão "Sair" (só faz sentido dentro da página com senha)."""
    if MARCADOR not in template:
        raise ErroPainel(f"o modelo do painel não contém o marcador {MARCADOR}")
    texto_dados = serializar_dados(dados_do_perfil(dados, perfil))
    html = template.replace(MARCADOR, texto_dados, 1)
    html = _inline_js(_inline_css(html, Path(pasta_painel)), Path(pasta_painel))
    # versão do programa (modelo + JS + CSS + logo), sem os dados: o painel aberto a compara com a nova
    html = html.replace(MARCADOR_VERSAO, "sha256-" + hashlib.sha256(
        html.replace(texto_dados, "", 1).encode("utf-8")).hexdigest()[:16])
    html = html.replace(MARCADOR_META, metas_publicas(url_publica))
    html = html.replace(MARCADOR_LOGO, _logo_data_uri(Path(pasta_painel)))
    html = html.replace(MARCADOR_SAIR, "sim" if protegido else "nao").replace(MARCADOR_PERFIL, perfil)
    return _inserir_noindex(html) if noindex else html


def montar_login(modelo: str, usuarios: dict, paineis: dict, chave: bytes, pasta_painel: Path,
                 noindex: bool = False, url_publica=None) -> str:
    """Página de entrada (login) com um painel cifrado por perfil (cada um com a chave do próprio
    perfil) e a lista de usuários embutidos. `paineis`: {perfil: html do painel}."""
    for marcador in (MARCADOR_USUARIOS, MARCADOR_CIFRADO):
        if marcador not in modelo:
            raise ErroPainel(f"o modelo de login não contém o marcador {marcador}")
    pasta = Path(pasta_painel)
    html = _inline_js(_inline_css(modelo, pasta), pasta)
    html = html.replace(MARCADOR_META, metas_publicas(url_publica))
    html = html.replace(MARCADOR_LOGO, _logo_data_uri(pasta))
    html = html.replace(MARCADOR_USUARIOS, serializar_dados(usuarios), 1)
    cifrados = {perfil: cripto.cifrar_painel(html_app, cripto.chave_do_perfil(chave, perfil), perfil)
                for perfil, html_app in paineis.items()}
    html = html.replace(MARCADOR_CIFRADO, json.dumps(cifrados, separators=(",", ":")), 1)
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


def _url_publica(raiz: Path):
    """'url_publica' do config.json (ou None se ausente/ilegível)."""
    try:
        cfg = json.loads((raiz / "config.json").read_text(encoding="utf-8"))
        valor = cfg.get("url_publica")
        return valor if isinstance(valor, str) and valor.strip() else None
    except (OSError, ValueError, AttributeError):
        return None


def gerar_painel(conexao, exercicio: int, raiz: Path, agora: datetime = None,
                 noindex: bool = False, protegido: bool = False, saida: Path = None) -> Path:
    """Gera <raiz>/Painel do Prefeito.html (ou `saida`) e <raiz>/dados/dados_painel.json.
    Com `protegido`, o arquivo é a página de login com o painel cifrado; exige a chave do painel
    e ao menos um usuário, senão levanta ErroPainel (nunca publica sem proteção por engano)."""
    raiz = Path(raiz)
    modelo = raiz / "painel" / "template.html"
    if not modelo.is_file():
        raise ErroPainel(f"modelo do painel não encontrado: {modelo}")
    chave = usuarios = None
    if protegido:
        try:
            chave = cripto.carregar_chave(raiz)
            usuarios = cripto.carregar_usuarios(raiz, exigir_algum=True)
        except cripto.ErroCripto as erro:
            raise ErroPainel(f"painel protegido não gerado: {erro}") from None
    dados = build_dados(conexao, exercicio, agora)
    url = _url_publica(raiz)
    texto_modelo = modelo.read_text(encoding="utf-8")
    html = montar_html(texto_modelo, dados, raiz / "painel", noindex, url, protegido=protegido)
    if protegido:
        paineis = {perfil: montar_html(texto_modelo, dados, raiz / "painel", noindex, url,
                                       protegido=True, perfil=perfil) for perfil in cripto.PERFIS}
        html = montar_login((raiz / "painel" / MODELO_LOGIN).read_text(encoding="utf-8"), usuarios,
                            paineis, chave, raiz / "painel", noindex, url)
    escrever_atomico(raiz / "dados" / "dados_painel.json",
                     json.dumps(dados, ensure_ascii=False, indent=1))
    destino = Path(saida) if saida else raiz / NOME_SAIDA
    escrever_atomico(destino, html)
    return destino
