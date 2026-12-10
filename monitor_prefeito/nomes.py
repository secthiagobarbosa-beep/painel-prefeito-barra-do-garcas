"""Nomes de órgãos para exibição ("nome_curto") e utilitários de texto."""
import re
import unicodedata

_PREFIXO = re.compile(r"^SECRETARIA\s+MUNICIPAL\s+(?:DE|DA|DO|DAS|DOS)\s+", re.IGNORECASE)
_MINUSCULAS = {"de", "da", "do", "das", "dos", "e", "em", "para", "a", "o", "no", "na"}
# Acentos que costumam faltar (nomes vindos do PDF do QDD ou de fontes sem acentuação).
_ACENTOS = {
    "SAUDE": "Saúde", "EDUCACAO": "Educação", "ADMINISTRACAO": "Administração",
    "COMUNICACAO": "Comunicação", "ECONOMICO": "Econômico", "INCLUSAO": "Inclusão",
    "ASSISTENCIA": "Assistência", "SERVICOS": "Serviços", "MUNICIPIO": "Município",
    "SUSTENTAVEL": "Sustentável", "SUSTENTABILIDADE": "Sustentabilidade", "GESTAO": "Gestão",
    "FINANCAS": "Finanças", "SEGURANCA": "Segurança", "PUBLICA": "Pública",
    "PUBLICO": "Público", "TRANSITO": "Trânsito", "HABITACAO": "Habitação",
    "AGENCIA": "Agência", "PREVIDENCIA": "Previdência", "CAMARA": "Câmara",
    "FISCALIZACAO": "Fiscalização", "REGULACAO": "Regulação", "CRIANCA": "Criança",
    "JUVENTUDE": "Juventude", "ALIMENTACAO": "Alimentação", "CIENCIA": "Ciência",
    "TECNOLOGIA": "Tecnologia", "AGRICULTURA": "Agricultura", "CULTURA": "Cultura",
    "ARTICULACAO": "Articulação", "INOVACAO": "Inovação", "RELACOES": "Relações",
    "INSTITUCIONAIS": "Institucionais", "ORCAMENTO": "Orçamento", "TRIBUTARIA": "Tributária",
    "JURIDICOS": "Jurídicos", "JURIDICO": "Jurídico", "ASSUNTOS": "Assuntos",
}


def sem_acento(texto: str) -> str:
    base = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in base if not unicodedata.combining(c))


def limpar_nome(nome: str) -> str:
    """Remove caracteres de substituição, espaços duplicados e o prefixo 'NN - '."""
    nome = re.sub(r"^\s*\d+\s*-\s*", "", nome.replace("�", ""))
    return re.sub(r"\s+", " ", nome).strip()


def _palavra(palavra: str, primeira: bool) -> str:
    miolo = palavra.rstrip(",;.")
    sufixo = palavra[len(miolo):]
    if not primeira and miolo.lower() in _MINUSCULAS:
        return miolo.lower() + sufixo
    if sem_acento(miolo) == miolo and miolo.upper() in _ACENTOS:  # acento ausente: restaura
        return _ACENTOS[miolo.upper()] + sufixo
    return miolo.capitalize() + sufixo


def nome_curto(nome: str) -> str:
    """"SECRETARIA MUNICIPAL DE EDUCAÇÃO, ESPORTE E LAZER" -> "Educação, Esporte e Lazer".
    Órgãos sem o prefixo "SECRETARIA MUNICIPAL" ficam só com o nome capitalizado."""
    texto = _PREFIXO.sub("", limpar_nome(nome))
    palavras = texto.split(" ")
    return " ".join(_palavra(p, i == 0) for i, p in enumerate(palavras))
