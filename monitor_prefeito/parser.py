"""Interpretação da hierarquia achatada devolvida pela API de despesas.

A API devolve uma árvore em pré-ordem, toda no campo ``orgao_descricao``:

    0 DESPESAS > 1 função (2 díg.) > 2 órgão (2) > 3 programa (4)
      > 4 ação (4) > 5 elemento (10) > 6 credor (2, prefixo = código do órgão)

Ambiguidades (2 e 4 dígitos) são resolvidas com: pilha de nós abertos,
restrições de tipo de código, tabela das funções de governo (código + nome),
o prefixo do credor (igual ao código do órgão) e a "soma fechada" (um nó está
completo quando a soma dos filhos é igual aos seus valores).
"""
import math
import re
import unicodedata
from collections import OrderedDict
from dataclasses import dataclass, asdict, replace

RAIZ, FUNCAO, ORGAO, PROGRAMA, ACAO, ELEMENTO, CREDOR = range(7)
NOMES_NIVEL = ("raiz", "função", "órgão", "programa", "ação", "elemento", "credor")
TOLERANCIA = 0.01
_PADRAO = re.compile(r"^\s*(\d+)\s*-\s*(.*?)\s*$")


def _normalizar(texto):
    sem_acento = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return re.sub(r"[^A-Z0-9]+", " ", sem_acento.upper()).strip()


# Funções de governo (Portaria MOG 42/1999).
_FUNCOES_BRUTAS = {
    "01": "Legislativa", "02": "Judiciária", "03": "Essencial à Justiça",
    "04": "Administração", "05": "Defesa Nacional", "06": "Segurança Pública",
    "07": "Relações Exteriores", "08": "Assistência Social",
    "09": "Previdência Social", "10": "Saúde", "11": "Trabalho",
    "12": "Educação", "13": "Cultura", "14": "Direitos da Cidadania",
    "15": "Urbanismo", "16": "Habitação", "17": "Saneamento",
    "18": "Gestão Ambiental", "19": "Ciência e Tecnologia",
    "20": "Agricultura", "21": "Organização Agrária", "22": "Indústria",
    "23": "Comércio e Serviços", "24": "Comunicações", "25": "Energia",
    "26": "Transporte", "27": "Desporto e Lazer", "28": "Encargos Especiais",
    "99": "Reserva de Contingência",
}
FUNCOES_CONHECIDAS = {(c, _normalizar(n)) for c, n in _FUNCOES_BRUTAS.items()}


@dataclass(frozen=True)
class Linha:
    """Linha no nível de credor, com todo o contexto hierárquico."""
    funcao: str
    orgao: str
    programa: str
    acao: str
    elemento: str
    credor: str
    empenhado: float
    liquidado: float
    pago: float

    @property
    def orgao_codigo(self):
        return self.orgao.split(" - ", 1)[0].strip()

    def como_dict(self):
        return asdict(self)


@dataclass(frozen=True)
class TotalOrgao:
    funcao: str
    orgao: str
    empenhado: float
    liquidado: float
    pago: float


@dataclass(frozen=True)
class ResultadoParse:
    linhas: tuple
    orgaos: tuple
    avisos: tuple


class _No:
    __slots__ = ("nivel", "codigo", "texto", "valores", "soma", "n_filhos")

    def __init__(self, nivel, codigo, texto, valores):
        self.nivel = nivel
        self.codigo = codigo
        self.texto = texto
        self.valores = valores
        self.soma = [0.0, 0.0, 0.0]
        self.n_filhos = 0

    def somar_filho(self, valores):
        self.n_filhos += 1
        for i, v in enumerate(valores):
            self.soma[i] += v

    def fechado(self):
        """Soma dos filhos igual aos valores do próprio nó (e há filhos)."""
        return self.n_filhos > 0 and all(
            abs(a - b) <= TOLERANCIA + 1e-6 for a, b in zip(self.soma, self.valores))

    def zerado(self):
        return all(abs(v) <= 1e-9 for v in self.valores)


class _Parser:
    def __init__(self):
        self.pilha = [_No(RAIZ, "", "DESPESAS", (0.0, 0.0, 0.0))]
        self.linhas = []
        self.orgaos = []
        self.nos_validar = []
        self.avisos = []

    def _aberto(self, nivel):
        for no in self.pilha:
            if no.nivel == nivel:
                return no
        return None

    # --- classificação -------------------------------------------------
    def _classificar(self, codigo, nome, valores, indice):
        tamanho = len(codigo)
        if tamanho == 10:
            return ELEMENTO
        if tamanho == 4:
            return self._programa_ou_acao(codigo, valores)
        if tamanho == 2:
            return self._dois_digitos(codigo, nome, indice)
        self.avisos.append(f"Linha {indice}: código com {tamanho} dígitos não reconhecido: {codigo}")
        return None

    def _programa_ou_acao(self, codigo, valores):
        programa = self._aberto(PROGRAMA)
        topo = self.pilha[-1]
        if programa is None:
            return PROGRAMA
        if topo.nivel == PROGRAMA:
            return ACAO
        if not programa.fechado():
            return ACAO
        linha_zerada = all(abs(v) <= 1e-9 for v in valores)
        if linha_zerada and not codigo.startswith("0"):
            return ACAO  # ação sem movimento após programa já fechado
        return PROGRAMA

    def _dois_digitos(self, codigo, nome, indice):
        if (codigo, _normalizar(nome)) in FUNCOES_CONHECIDAS:
            return FUNCAO
        topo = self.pilha[-1]
        orgao = self._aberto(ORGAO)
        if topo.nivel in (ELEMENTO, CREDOR):
            if orgao is not None and codigo == orgao.codigo:
                return CREDOR
            elemento = self._aberto(ELEMENTO)
            if not elemento.fechado():
                self.avisos.append(
                    f"Linha {indice}: credor com prefixo {codigo} diferente do órgão "
                    f"{orgao.codigo if orgao else '?'}")
                return CREDOR
        funcao = self._aberto(FUNCAO)
        if funcao is None:
            return FUNCAO
        if topo is funcao and funcao.n_filhos == 0:
            return ORGAO  # primeiro filho de uma função recém-aberta
        if funcao.fechado():
            self.avisos.append(
                f"Linha {indice}: função fora da tabela padrão ({codigo} - {nome}); "
                "tratada como nova função porque a anterior está com a soma fechada")
            return FUNCAO
        return ORGAO  # função anterior ainda aberta: novo órgão da mesma função

    # --- construção ----------------------------------------------------
    def processar(self, itens):
        for indice, item in enumerate(itens, start=1):
            try:
                texto = str(item["orgao_descricao"]).strip()
                valores = tuple(float(item.get(c) or 0.0) for c in
                                ("vlr_empenhado", "vlr_liquidado", "vlr_pago"))
                if not all(math.isfinite(v) for v in valores):
                    raise ValueError("valor monetário inválido")
            except (KeyError, TypeError, ValueError, AttributeError) as erro:
                self.avisos.append(f"Linha {indice}: item inválido ({erro!r}); ignorado")
                continue
            self._processar_linha(indice, texto, valores)
        self._validar()

    def _processar_linha(self, indice, texto, valores):
        casou = _PADRAO.match(texto)
        if casou is None:
            if indice == 1 and _normalizar(texto) == "DESPESAS":
                self.pilha[0] = _No(RAIZ, "", texto, valores)
            else:
                self.avisos.append(f"Linha {indice}: descrição sem código: {texto!r}; ignorada")
            return
        codigo, nome = casou.group(1), casou.group(2)
        nivel = self._classificar(codigo, nome, valores, indice)
        if nivel is None:
            return
        while self.pilha[-1].nivel >= nivel:
            self.pilha.pop()
        pai = self.pilha[-1]
        if pai.nivel != nivel - 1:
            self.avisos.append(
                f"Linha {indice}: {NOMES_NIVEL[nivel]} {codigo} sem {NOMES_NIVEL[nivel - 1]} "
                f"aberto (pai = {NOMES_NIVEL[pai.nivel]})")
        no = _No(nivel, codigo, texto if nivel != CREDOR else nome, valores)
        pai.somar_filho(valores)
        self.pilha.append(no)
        if nivel == ORGAO:
            self.orgaos.append((self._contexto(FUNCAO), no))
            self.nos_validar.append(no)
        elif nivel in (PROGRAMA, ACAO, ELEMENTO):
            self.nos_validar.append(no)
        elif nivel == CREDOR:
            self._emitir(no, indice)

    def _contexto(self, nivel):
        no = self._aberto(nivel)
        return no.texto if no else ""

    def _emitir(self, no, indice):
        contexto = {n: self._contexto(n) for n in (FUNCAO, ORGAO, PROGRAMA, ACAO, ELEMENTO)}
        faltando = [NOMES_NIVEL[n] for n, v in contexto.items() if not v]
        if faltando:
            self.avisos.append(f"Linha {indice}: credor {no.texto!r} sem {', '.join(faltando)}")
        self.linhas.append(Linha(
            funcao=contexto[FUNCAO], orgao=contexto[ORGAO], programa=contexto[PROGRAMA],
            acao=contexto[ACAO], elemento=contexto[ELEMENTO], credor=no.texto,
            empenhado=no.valores[0], liquidado=no.valores[1], pago=no.valores[2]))

    def _validar(self):
        for campo, total in zip(("empenhado", "liquidado", "pago"), self.pilha[0].valores):
            soma = sum(round(getattr(linha, campo) * 100) for linha in self.linhas)
            if abs(soma - round(total * 100)) > 1:
                self.avisos.append(f"DESPESAS: total {campo} difere da soma dos credores")
        for no in self.nos_validar:
            rotulo = f"{NOMES_NIVEL[no.nivel]} {no.texto}"
            if no.n_filhos == 0:
                if not no.zerado():
                    self.avisos.append(f"{rotulo}: valores sem nós filhos")
                continue
            if not no.fechado():
                self.avisos.append(
                    f"{rotulo}: soma dos filhos {[round(s, 2) for s in no.soma]} difere "
                    f"dos valores {[round(v, 2) for v in no.valores]}")


def interpretar(itens):
    """Converte a lista achatada da API em linhas de credor.

    Nunca levanta exceção por inconsistência dos dados: devolve avisos.
    """
    analisador = _Parser()
    if not isinstance(itens, list):
        return ResultadoParse((), (), ("Resposta não é uma lista JSON",))
    analisador.processar(itens)
    orgaos = tuple(TotalOrgao(funcao, n.texto, *n.valores) for funcao, n in analisador.orgaos)
    return ResultadoParse(tuple(analisador.linhas), orgaos, tuple(analisador.avisos))


def filtrar_orgao(linhas, codigo):
    """Mantém só as linhas do órgão com o código informado (ex.: "13")."""
    return tuple(l for l in linhas if l.orgao_codigo == codigo)


def chave_linha(linha):
    """Chave de unicidade de um credor dentro de um snapshot."""
    return (linha.funcao, linha.orgao, linha.programa, linha.acao, linha.elemento, linha.credor)


def consolidar_linhas(linhas):
    """Soma as linhas de chave idêntica (a API às vezes lista o mesmo credor duas vezes
    no mesmo elemento, com valores distintos). Preserva a ordem da primeira ocorrência."""
    grupos = OrderedDict()
    for l in linhas:
        k = chave_linha(l)
        grupos[k] = [grupos[k][0], *(a + b for a, b in zip(grupos[k][1:],
                     (l.empenhado, l.liquidado, l.pago)))] if k in grupos else             [l, l.empenhado, l.liquidado, l.pago]
    return tuple(replace(base, empenhado=round(e, 2), liquidado=round(li, 2), pago=round(pg, 2))
                 for base, e, li, pg in grupos.values())
