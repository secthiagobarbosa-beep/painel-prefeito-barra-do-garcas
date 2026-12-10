"""QDD: leitura do PDF do Anexo 11 (vários órgãos) por posição x do texto.

Cada dotação é atribuída ao órgão cujo cabeçalho a antecede; os totais de órgão
("TOTAL DO ÓRGÃO") são usados para validar a soma das dotações de cada órgão.
"""
import io
import re
import unicodedata
from decimal import Decimal, InvalidOperation

from .qdd_rede import ErroQdd

COLUNAS_VALOR = ("cred_orc_supl", "cred_esp_extra", "autorizado_total", "realizado_anterior",
                 "empenhado_mes", "anulado_mes", "realizado_total", "saldo")
CAMPOS_LINHA = ("orgao_codigo", "orgao_nome", "unidade_codigo", "unidade_nome", "funcao", "subfuncao", "programa", "acao",
                "elemento", "fonte", "codigo_completo", "titulo", *COLUNAS_VALOR)
# Limites de x (início do texto, alinhado à direita) entre as 8 colunas numéricas.
_LIMITES_X = (400.0, 455.0, 520.0, 585.0, 650.0, 715.0, 790.0)
_X_MIN_VALOR = 340.0
_Y_CABECALHO, _Y_RODAPE, _TOLERANCIA_Y = 425.0, 36.0, 3.0
_RE_VALOR = re.compile(r"^\s*-?\d{1,3}(?:\.\d{3})*,\d{2}\s*$")
_RE_CODIGO = re.compile(r"^(\d{2})\.(\d{3})\.(\d{4})\.(\d{4})-(\d{10})-(\d{11})$")
_RE_PERIODO = re.compile(
    r"^(JANEIRO|FEVEREIRO|MARCO|ABRIL|MAIO|JUNHO|JULHO|AGOSTO|SETEMBRO|OUTUBRO|NOVEMBRO|"
    r"DEZEMBRO)/(\d{4})$")
_MESES = ("JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO",
          "SETEMBRO", "OUTUBRO", "NOVEMBRO", "DEZEMBRO")


def _sem_acento(texto: str) -> str:
    base = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in base if not unicodedata.combining(c)).upper().strip()


def _decimal(texto: str) -> Decimal:
    try:
        return Decimal(texto.strip().replace(".", "").replace(",", "."))
    except InvalidOperation as erro:
        raise ErroQdd(f"valor inválido no PDF: {texto!r}") from erro


def _indice_coluna(x: float) -> int:
    return sum(x >= limite for limite in _LIMITES_X)


def _itens_da_pagina(pagina) -> list:
    itens = []

    def visitante(texto, _cm, matriz, _fonte, _tamanho):
        if texto.strip():
            itens.append((matriz[5], matriz[4], texto))

    pagina.extract_text(visitor_text=visitante)
    return itens


def _agrupar_linhas(itens: list) -> list:
    """Agrupa itens por proximidade vertical; devolve listas de (x, texto) da mais alta à mais baixa."""
    linhas, atual, y_ref = [], [], None
    for y, x, texto in sorted(itens, key=lambda i: (-i[0], i[1])):
        if y_ref is not None and y_ref - y > _TOLERANCIA_Y:
            linhas.append(sorted(atual))
            atual = []
        if not atual:
            y_ref = y
        atual.append((x, texto))
    if atual:
        linhas.append(sorted(atual))
    return linhas


def _valores_da_linha(itens: list) -> list:
    """Oito Decimals (célula vazia = 0) mapeados pela posição x; None se não há números."""
    valores, achou = [Decimal(0)] * 8, False
    for x, texto in itens:
        if x >= _X_MIN_VALOR and _RE_VALOR.match(texto):
            coluna = _indice_coluna(x)
            if achou and valores[coluna] != 0:
                raise ErroQdd(f"dois valores na mesma coluna ({coluna}): {texto!r}")
            valores[coluna], achou = _decimal(texto), True
    return valores if achou else None


def _texto_rotulo(itens: list) -> str:
    return " ".join(t.strip() for x, t in itens if not (x >= _X_MIN_VALOR and _RE_VALOR.match(t)))


def _periodo(itens: list):
    for _, _, texto in itens:
        achou = _RE_PERIODO.match(_sem_acento(texto))
        if achou:
            return _MESES.index(achou.group(1)) + 1, int(achou.group(2))
    return None


def _nova_dotacao(orgao: dict, unidade: dict, codigo: str, itens: list, valores: list) -> dict:
    funcao, subfuncao, programa, acao, elemento, fonte = _RE_CODIGO.match(codigo).groups()
    titulo = " ".join(t.strip() for x, t in itens if x >= 100 and not _RE_CODIGO.match(t.strip())
                      and not (x >= _X_MIN_VALOR and _RE_VALOR.match(t)))
    linha = {"orgao_codigo": orgao["codigo"], "orgao_nome": orgao["nome"],
             "unidade_codigo": unidade["codigo"], "unidade_nome": unidade["nome"],
             "funcao": funcao, "subfuncao": subfuncao, "programa": programa, "acao": acao,
             "elemento": elemento, "fonte": fonte, "codigo_completo": codigo, "titulo": titulo}
    linha.update({c: float(v) for c, v in zip(COLUNAS_VALOR, valores)})
    linha["_decimais"] = valores
    return linha


def _cabecalho_orgao(itens: list):
    """('02', 'PODER EXECUTIVO MUNICIPAL') se a linha é o cabeçalho de órgão ('02  NOME')."""
    if len(itens) >= 2 and itens[0][0] < 40 and re.fullmatch(r"\d{2}", itens[0][1].strip()) \
            and not re.fullmatch(r"\d{3}", itens[1][1].strip()):
        return itens[0][1].strip(), " ".join(t.strip() for _, t in itens[1:])
    return None


def _cabecalho_unidade(itens: list):
    """('13', '001', 'NOME') se a linha é o cabeçalho de unidade orçamentária ('13  001  NOME')."""
    if len(itens) >= 3 and re.fullmatch(r"\d{2}", itens[0][1].strip()) and itens[0][0] < 40 \
            and re.fullmatch(r"\d{3}", itens[1][1].strip()):
        return itens[0][1].strip(), itens[1][1].strip(), " ".join(t.strip() for _, t in itens[2:])
    return None


def _validar_linha(linha: dict) -> list:
    v = linha["_decimais"]
    problemas = []
    if v[0] + v[1] != v[2]:
        problemas.append("autorizado != créditos orçamentários + especiais")
    if v[3] + v[4] - v[5] != v[6]:
        problemas.append("realizado != anterior + empenhado - anulado")
    if v[2] - v[6] != v[7]:
        problemas.append("saldo != autorizado - realizado")
    return [f"{linha['codigo_completo']}: {p}" for p in problemas]


def _comparar_totais(nome: str, esperado: list, linhas: list, ignorar=()) -> list:
    """Compara a soma das dotações com a linha de total (colunas em `ignorar` são puladas)."""
    soma = [sum((l["_decimais"][i] for l in linhas), Decimal(0)) for i in range(8)]
    return [f"{nome}: soma das dotações difere do total em {COLUNAS_VALOR[i]} "
            f"({soma[i]} != {esperado[i]})"
            for i in range(8) if i not in ignorar and soma[i] != esperado[i]]




_ZEROS = [Decimal(0)] * 8


class _Leitor:
    """Máquina de estados sobre as linhas do PDF (órgão atual, unidade atual, acumuladores)."""

    def __init__(self):
        self.orgao = {"codigo": "", "nome": ""}
        self.unidade = {"codigo": "", "nome": ""}
        self.dotacoes, self.avisos = [], []
        self.da_unidade, self.da_orgao = [], []
        self.totais_orgao, self.total_geral = {}, None

    def _tratar_dotacao(self, linha, codigo, valores):
        if not self.orgao["codigo"]:
            self.avisos.append(f"{codigo}: dotação antes de qualquer órgão/unidade")
        dotacao = _nova_dotacao(self.orgao, self.unidade, codigo, linha,
                                valores if valores is not None else _ZEROS)
        self.dotacoes.append(dotacao)
        self.da_unidade.append(dotacao)
        self.da_orgao.append(dotacao)

    def _fechar_unidade(self, valores):
        nome = f"unidade {self.orgao['codigo']}.{self.unidade['codigo']}"
        self.avisos += _comparar_totais(nome, valores or _ZEROS, self.da_unidade)
        self.da_unidade = []

    def _fechar_orgao(self, valores):
        codigo = self.orgao["codigo"]
        # A linha "TOTAL DO ÓRGÃO" do portal omite a coluna de créditos especiais (índice 1).
        self.avisos += _comparar_totais(f"órgão {codigo}", valores or _ZEROS, self.da_orgao,
                                        ignorar=(1,))
        if valores is not None:
            self.totais_orgao[codigo] = valores
        self.da_orgao = []

    def linha(self, linha: list):
        rotulo, valores = _sem_acento(_texto_rotulo(linha)), _valores_da_linha(linha)
        codigo = next((t.strip() for x, t in linha if x < 100 and _RE_CODIGO.match(t.strip())),
                      None)
        if codigo:
            self._tratar_dotacao(linha, codigo, valores)
        elif rotulo.startswith("TOTAL DA UNIDADE"):
            self._fechar_unidade(valores)
        elif rotulo.startswith("TOTAL DO ORGAO"):
            self._fechar_orgao(valores)
        elif rotulo.startswith("TOTAL GERAL") or rotulo == "TOTAL":
            self.total_geral = valores if valores is not None else self.total_geral
        elif (unid := _cabecalho_unidade(linha)):
            self.orgao = {**self.orgao, "codigo": unid[0]}
            self.unidade = {"codigo": unid[1], "nome": unid[2]}
            self.da_unidade = []
        elif (org := _cabecalho_orgao(linha)):
            self.orgao = {"codigo": org[0], "nome": org[1]}
            self.da_orgao, self.da_unidade = [], []


def _ler_paginas(pdf_bytes: bytes):
    from pypdf import PdfReader  # import tardio: só quem lê PDF precisa da dependência
    try:
        return PdfReader(io.BytesIO(pdf_bytes)).pages
    except Exception as erro:  # noqa: BLE001 - pypdf lança vários tipos
        raise ErroQdd(f"PDF ilegível: {erro}") from erro


def analisar_anexo11(pdf_bytes: bytes) -> dict:
    """Interpreta o PDF (um ou vários órgãos). Devolve {'linhas', 'avisos', 'mes', 'exercicio',
    'totais_orgao'}; avisos listam toda divergência de validação (nunca lança por soma)."""
    leitor, periodo = _Leitor(), None
    for pagina in _ler_paginas(pdf_bytes):
        itens = _itens_da_pagina(pagina)
        periodo = periodo or _periodo(itens)
        for linha in _agrupar_linhas([i for i in itens if _Y_RODAPE < i[0] < _Y_CABECALHO]):
            leitor.linha(linha)
    avisos = [a for d in leitor.dotacoes for a in _validar_linha(d)] + leitor.avisos
    if leitor.da_orgao:
        avisos.append(f"dotações do órgão {leitor.orgao['codigo']} sem 'TOTAL DO ÓRGÃO' para conferir")
    if not leitor.totais_orgao:
        avisos.append("nenhum total de órgão encontrado no PDF")
    if not leitor.dotacoes:
        avisos.append("nenhuma dotação encontrada no PDF")
    for d in leitor.dotacoes:
        d.pop("_decimais")
    mes, exercicio = periodo or (None, None)
    return {"linhas": leitor.dotacoes, "avisos": avisos, "mes": mes, "exercicio": exercicio,
            "totais_orgao": {k: [float(x) for x in v] for k, v in leitor.totais_orgao.items()},
            "total_geral": [float(x) for x in leitor.total_geral] if leitor.total_geral else None}


def agregar_por_orgao(linhas: list) -> dict:
    """{orgao_codigo: {'autorizado','realizado','saldo','acoes': {codigo_acao: {...}}}}
    somando as dotações (função pura sobre as linhas já lidas)."""
    saida = {}
    for l in linhas:
        org = saida.setdefault(l["orgao_codigo"], {
            "nome": l["orgao_nome"], "autorizado": 0.0, "realizado": 0.0, "saldo": 0.0,
            "acoes": {}})
        acao = org["acoes"].setdefault(l["acao"], {"autorizado": 0.0, "realizado": 0.0,
                                                   "saldo": 0.0})
        for destino in (org, acao):
            destino["autorizado"] += l["autorizado_total"]
            destino["realizado"] += l["realizado_total"]
            destino["saldo"] += l["saldo"]
    for org in saida.values():
        for item in (org, *org["acoes"].values()):
            for chave in ("autorizado", "realizado", "saldo"):
                item[chave] = round(item[chave], 2)
    return saida
