"""Proteção do painel por usuário e senha (criptografia de verdade, feita no navegador).

Desenho: uma chave aleatória de 256 bits (a "chave do painel", K) cifra o painel inteiro com
AES-256-GCM. Cada usuário recebe uma cópia de K cifrada com uma chave derivada da senha dele
(PBKDF2-SHA256). Quem não tem usuário e senha não consegue ler o painel, nem com o código-fonte.
O mesmo formato é lido pelo JavaScript de painel/login.js (WebCrypto).
"""
import base64
import gzip
import hashlib
import json
import os
import re
import secrets
import tempfile
import unicodedata
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

VERSAO = 2
PERFIS = ("completo", "tv")
PERFIL_PADRAO = "completo"
INFO_PERFIL = "monitor-prefeito:perfil:"
KDF = "PBKDF2-SHA256"
ITERACOES = 600_000
ITERACOES_MINIMAS = 100_000
TAM_CHAVE = 32
TAM_SAL = 16
TAM_IV = 12
SENHA_MINIMA = 12
TAM_ID = 16
NOME_VALIDO = re.compile(r"^[\w.-]{3,32}$")
AAD_PAINEL = b"monitor-prefeito:painel:v1"
ENV_CHAVE = "CHAVE_PAINEL"
ENV_PASTA_SEGREDO = "MONITOR_SEGREDO_DIR"
ENV_USUARIOS = "MONITOR_USUARIOS_JSON"
NOME_CHAVE = "chave_painel.txt"
NOME_CHAVE_ANTERIOR = "chave_painel_anterior.txt"
ENV_CHAVE_ANTERIOR = "CHAVE_PAINEL_ANTERIOR"
NOME_NOMES = "usuarios_nomes.json"
NOME_USUARIOS = "usuarios.json"


class ErroCripto(Exception):
    """Falha de proteção (chave ou usuários ausentes/inválidos, senha incorreta)."""


def b64(dados: bytes) -> str:
    return base64.b64encode(dados).decode("ascii")


def de_b64(texto: str) -> bytes:
    return base64.b64decode(texto, validate=True)


def normalizar_usuario(nome: str) -> str:
    return unicodedata.normalize("NFC", nome).strip().lower()


def validar_nome(nome: str) -> str:
    """Nome de usuário: letras, números, ponto, hífen e sublinhado, de 3 a 32 caracteres."""
    nome = (nome or "").strip()
    if not NOME_VALIDO.match(nome):
        raise ErroCripto("O nome do usuário deve ter de 3 a 32 caracteres, só letras, números, "
                         "ponto, hífen ou sublinhado (sem espaços).")
    return nome


def novo_id() -> str:
    return secrets.token_hex(TAM_ID)


SENHAS_COMUNS = (
    "senha", "password", "passw0rd", "123456", "12345678", "123456789", "1234567890", "12345678901",
    "123456789012", "1234567890123", "0123456789", "987654321", "111111111111", "000000000000",
    "qwerty", "qwertyuiop", "asdfgh", "zxcvbn", "abcdef", "abc123", "admin", "administrador",
    "letmein", "welcome", "bemvindo", "iloveyou", "teamo", "mudar123", "trocar123", "mudeme",
    "brasil", "mato grosso", "matogrosso", "futebol", "flamengo", "corinthians", "palmeiras",
    "gabinete", "prefeito", "prefeitura", "barradogarcas", "barradogarças", "garcas", "garças",
    "secretario", "secretaria", "painel", "monitor", "orcamento", "orçamento", "dragon", "master",
)
_SEQUENCIAS = ("0123456789", "abcdefghijklmnopqrstuvwxyz", "qwertyuiopasdfghjklzxcvbnm")


def _e_sequencia(texto: str) -> bool:
    if len(texto) < 6:
        return False
    for base in _SEQUENCIAS:
        for fonte in (base, base[::-1]):
            if texto in fonte:
                return True
    return False


def validar_senha(senha: str, usuario: str = None) -> None:
    if len(senha) < SENHA_MINIMA:
        raise ErroCripto(f"A senha precisa ter pelo menos {SENHA_MINIMA} caracteres.")
    baixa = unicodedata.normalize("NFC", senha).lower()
    fraca = (len(set(baixa)) <= 2 or _e_sequencia(baixa)
             or any(palavra in baixa for palavra in SENHAS_COMUNS)
             or bool(usuario and len(normalizar_usuario(usuario)) >= 3
                     and normalizar_usuario(usuario) in baixa))
    if fraca:
        raise ErroCripto("Essa senha é fraca demais (repetida, em sequência, comum, com o nome da "
                         "prefeitura ou com o nome do usuário). Use uma frase longa e pouco "
                         "previsível, por exemplo quatro palavras sem relação entre si.")


def _entrada_senha(usuario: str, senha: str) -> bytes:
    """O usuário entra na derivação: sem o nome certo a senha certa não abre nada."""
    return (normalizar_usuario(usuario) + "\n" + unicodedata.normalize("NFC", senha)).encode("utf-8")


def derivar_chave_envoltorio(usuario: str, senha: str, sal: bytes, iteracoes: int = ITERACOES) -> bytes:
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=sal, iterations=iteracoes)
    return kdf.derive(_entrada_senha(usuario, senha))


def gerar_chave() -> bytes:
    return secrets.token_bytes(TAM_CHAVE)


def validar_perfil(perfil: str) -> str:
    if perfil not in PERFIS:
        raise ErroCripto(f"Perfil desconhecido: {perfil!r} (use {' ou '.join(PERFIS)}).")
    return perfil


def chave_do_perfil(chave: bytes, perfil: str) -> bytes:
    """Chave da página de cada perfil, derivada da chave mestra (HKDF-SHA256). Quem tem só a chave
    do perfil "tv" não consegue calcular a do "completo", nem a do banco, nem a mestra."""
    info = (INFO_PERFIL + validar_perfil(perfil)).encode("ascii")
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=info).derive(chave)


def criar_entrada(usuario: str, senha: str, chave: bytes, iteracoes: int = ITERACOES,
                  ident: str = None, perfil: str = PERFIL_PADRAO) -> dict:
    """Entrada de usuarios.json: a chave DO PERFIL (nunca a mestra) cifrada com usuário+senha.
    O id é aleatório (nenhum nome, nem hash de nome, fica no arquivo público); AAD = id."""
    validar_senha(senha, usuario)
    ident = ident or novo_id()
    sal = secrets.token_bytes(TAM_SAL)
    iv = secrets.token_bytes(TAM_IV)
    envoltorio = derivar_chave_envoltorio(usuario, senha, sal, iteracoes)
    cifrado = AESGCM(envoltorio).encrypt(iv, chave_do_perfil(chave, perfil), ident.encode("ascii"))
    return {"id": ident, "perfil": perfil, "sal": b64(sal), "iv": b64(iv), "chave": b64(cifrado)}


def abrir_entrada(entrada: dict, usuario: str, senha: str, iteracoes: int = ITERACOES) -> bytes:
    """Devolve a chave do perfil da entrada ou levanta ErroCripto (usuário ou senha incorretos)."""
    try:
        envoltorio = derivar_chave_envoltorio(usuario, senha, de_b64(entrada["sal"]), iteracoes)
        return AESGCM(envoltorio).decrypt(de_b64(entrada["iv"]), de_b64(entrada["chave"]),
                                          entrada["id"].encode("ascii"))
    except (InvalidTag, ValueError, KeyError):
        raise ErroCripto("Usuário ou senha incorretos.") from None


def abrir_usuarios(usuarios: dict, usuario: str, senha: str):
    """Como o navegador: tenta cada entrada até uma abrir. Devolve (perfil, chave do perfil)."""
    for entrada in usuarios["usuarios"]:
        try:
            return entrada["perfil"], abrir_entrada(entrada, usuario, senha, usuarios["iteracoes"])
        except ErroCripto:
            continue
    raise ErroCripto("Usuário ou senha incorretos.")


def _aad_painel(perfil: str) -> bytes:
    return AAD_PAINEL + b":" + validar_perfil(perfil).encode("ascii")


def cifrar_painel(html: str, chave_perfil: bytes, perfil: str = PERFIL_PADRAO) -> str:
    """base64(iv + texto cifrado + etiqueta GCM), com a chave DO PERFIL."""
    iv = secrets.token_bytes(TAM_IV)
    return b64(iv + AESGCM(chave_perfil).encrypt(iv, html.encode("utf-8"), _aad_painel(perfil)))


def decifrar_painel(carga: str, chave_perfil: bytes, perfil: str = PERFIL_PADRAO) -> str:
    bruto = de_b64(carga)
    try:
        return AESGCM(chave_perfil).decrypt(bruto[:TAM_IV], bruto[TAM_IV:],
                                            _aad_painel(perfil)).decode("utf-8")
    except InvalidTag:
        raise ErroCripto("Chave do painel incorreta.") from None


# ---------- arquivos ----------

def pasta_segredo(raiz: Path) -> Path:
    return Path(os.environ.get(ENV_PASTA_SEGREDO) or Path(raiz) / "segredo")


def caminho_usuarios(raiz: Path) -> Path:
    return Path(os.environ.get(ENV_USUARIOS) or Path(raiz) / NOME_USUARIOS)


def gravar_bytes(destino: Path, dados: bytes) -> None:
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    descritor, tmp = tempfile.mkstemp(dir=destino.parent, prefix=destino.name + ".", suffix=".tmp")
    try:
        with os.fdopen(descritor, "wb") as arquivo:
            arquivo.write(dados)
        os.replace(tmp, destino)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _gravar_atomico(destino: Path, texto: str) -> None:
    gravar_bytes(destino, texto.encode("utf-8"))


def gravar_json(destino: Path, dados) -> None:
    _gravar_atomico(Path(destino), json.dumps(dados, ensure_ascii=False, indent=1) + "\n")


def gravar_chave(arquivo: Path, chave: bytes) -> None:
    _gravar_atomico(Path(arquivo), b64(chave) + "\n")


def ler_chave_texto(texto: str) -> bytes:
    try:
        chave = de_b64((texto or "").strip())
    except ValueError:
        raise ErroCripto("A chave do painel está em formato inválido.") from None
    if len(chave) != TAM_CHAVE:
        raise ErroCripto("A chave do painel precisa ter 256 bits (32 bytes).")
    return chave


def carregar_chave(raiz: Path) -> bytes:
    """Chave do painel: variável CHAVE_PAINEL (nuvem) ou segredo/chave_painel.txt (local)."""
    texto = os.environ.get(ENV_CHAVE, "").strip()
    if not texto:
        arquivo = pasta_segredo(raiz) / NOME_CHAVE
        if not arquivo.is_file():
            raise ErroCripto(
                "Não há chave do painel. Defina a variável CHAVE_PAINEL (segredo do GitHub) ou "
                "rode 'python usuarios.py iniciar' para criar segredo/chave_painel.txt.")
        texto = arquivo.read_text(encoding="utf-8")
    return ler_chave_texto(texto)


def usuarios_vazio() -> dict:
    return {"versao": VERSAO, "kdf": KDF, "iteracoes": ITERACOES, "usuarios": []}


def validar_usuarios(dados) -> dict:
    """Confere o esquema de usuarios.json; devolve o próprio dicionário."""
    if isinstance(dados, dict) and dados.get("versao") == 1:
        raise ErroCripto("usuarios.json está no formato antigo (versão 1, sem perfis). Apague os "
                         "usuários (use 'trocar-chave' ou esvazie o arquivo) e crie-os de novo.")
    if not isinstance(dados, dict) or dados.get("versao") != VERSAO or dados.get("kdf") != KDF:
        raise ErroCripto("usuarios.json em formato desconhecido.")
    if not isinstance(dados.get("iteracoes"), int) or dados["iteracoes"] < ITERACOES_MINIMAS:
        raise ErroCripto("usuarios.json: número de iterações inválido.")
    lista = dados.get("usuarios")
    if not isinstance(lista, list):
        raise ErroCripto("usuarios.json: lista de usuários inválida.")
    vistos = set()
    for entrada in lista:
        if not isinstance(entrada, dict) or set(entrada) != {"id", "perfil", "sal", "iv", "chave"} \
                or entrada["perfil"] not in PERFIS:
            raise ErroCripto("usuarios.json: entrada de usuário inválida.")
        if entrada["id"] in vistos:
            raise ErroCripto("usuarios.json: usuário repetido.")
        vistos.add(entrada["id"])
    return dados


def carregar_usuarios(raiz: Path, exigir_algum: bool = False) -> dict:
    caminho = caminho_usuarios(raiz)
    if not caminho.is_file():
        dados = usuarios_vazio()
    else:
        try:
            dados = validar_usuarios(json.loads(caminho.read_text(encoding="utf-8")))
        except ValueError:
            raise ErroCripto("usuarios.json não é um JSON válido.") from None
    if exigir_algum and not dados["usuarios"]:
        raise ErroCripto("Não há nenhum usuário cadastrado. Use 'Gerenciar usuários.bat' "
                         "(ou 'python usuarios.py adicionar NOME') e publique.")
    return dados



# ---------- banco de dados cifrado (branch "dados") ----------

CABECALHO_BANCO = b"MPDB\x02"          # marca + versão do formato (autenticado como AAD)
INFO_BANCO = b"monitor-prefeito:banco"


def chave_do_banco(chave: bytes) -> bytes:
    """Chave própria do banco, derivada da chave do painel (HKDF-SHA256): são chaves diferentes."""
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=INFO_BANCO).derive(chave)


def cifrar_banco(dados: bytes, chave: bytes) -> bytes:
    """cabeçalho (marca+versão) + nonce de 96 bits + AES-256-GCM."""
    nonce = secrets.token_bytes(TAM_IV)
    cifra = AESGCM(chave_do_banco(chave))
    return CABECALHO_BANCO + nonce + cifra.encrypt(nonce, gzip.compress(dados), CABECALHO_BANCO)


def decifrar_banco(bruto: bytes, chave: bytes) -> bytes:
    """Falha de forma definitiva (ErroCripto) se o arquivo foi alterado ou a chave não confere."""
    n = len(CABECALHO_BANCO)
    if bruto[:n] not in (b"MPDB\x01", CABECALHO_BANCO) or len(bruto) < n + TAM_IV + 16:
        raise ErroCripto("Arquivo do banco cifrado em formato desconhecido ou corrompido.")
    try:
        dados = AESGCM(chave_do_banco(chave)).decrypt(bruto[n:n + TAM_IV], bruto[n + TAM_IV:],
                                                      bruto[:n])
        return gzip.decompress(dados) if bruto[:n] == CABECALHO_BANCO else dados
    except InvalidTag:
        raise ErroCripto("Banco cifrado alterado ou chave do painel incorreta.") from None
