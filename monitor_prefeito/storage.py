"""Persistência em SQLite (snapshots mensais de todos os órgãos, deduplicados por hash)."""
import hashlib
import json
import sqlite3
from pathlib import Path

from . import qdd_db
from .parser import Linha

STATUS_OK = "ok"
STATUS_ERRO = "erro"
STATUS_CONFIRMADO = "confirmado"  # coleta bem-sucedida sem mudança (não é snapshot)

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS coletas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    data_hora TEXT NOT NULL,
    exercicio INTEGER NOT NULL,
    mes INTEGER NOT NULL,
    hash_conteudo TEXT,
    n_linhas INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    mensagem TEXT,
    json_bruto TEXT
);
CREATE INDEX IF NOT EXISTS ix_coletas_em ON coletas (exercicio, mes, status, id);
CREATE TABLE IF NOT EXISTS linhas (
    coleta_id INTEGER NOT NULL REFERENCES coletas(id),
    mes INTEGER NOT NULL,
    funcao TEXT, orgao TEXT, programa TEXT, acao TEXT, elemento TEXT, credor TEXT,
    empenhado REAL, liquidado REAL, pago REAL
);
CREATE INDEX IF NOT EXISTS ix_linhas_coleta ON linhas (coleta_id);
CREATE TABLE IF NOT EXISTS execucoes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    data_hora TEXT NOT NULL,
    modo TEXT NOT NULL,
    ok INTEGER NOT NULL,
    mensagem TEXT
);
"""
_COLUNAS = ("funcao", "orgao", "programa", "acao", "elemento", "credor",
            "empenhado", "liquidado", "pago")


def abrir(caminho) -> sqlite3.Connection:
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    conexao = sqlite3.connect(str(caminho), timeout=30)  # tolera bloqueio (pasta sincronizada)
    conexao.row_factory = sqlite3.Row
    conexao.executescript(_ESQUEMA)
    qdd_db.criar_tabelas(conexao)
    return conexao


def calcular_hash(linhas) -> str:
    """Hash estável do conteúdo (independe da ordem e de ruído de ponto flutuante)."""
    canonico = sorted(
        [l.funcao, l.orgao, l.programa, l.acao, l.elemento, l.credor,
         round(l.empenhado, 2), round(l.liquidado, 2), round(l.pago, 2)]
        for l in linhas)
    texto = json.dumps(canonico, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def ultimo_snapshot(conexao, exercicio: int, mes: int):
    return conexao.execute(
        "SELECT * FROM coletas WHERE exercicio=? AND mes=? AND status=? "
        "ORDER BY id DESC LIMIT 1", (exercicio, mes, STATUS_OK)).fetchone()


def registrar_snapshot(conexao, data_hora, exercicio, mes, linhas, json_bruto, mensagem="") -> int:
    with conexao:
        cursor = conexao.execute(
            "INSERT INTO coletas (data_hora, exercicio, mes, hash_conteudo, n_linhas, status, "
            "mensagem, json_bruto) VALUES (?,?,?,?,?,?,?,?)",
            (data_hora, exercicio, mes, calcular_hash(linhas), len(linhas), STATUS_OK,
             mensagem, json_bruto))
        coleta_id = cursor.lastrowid
        conexao.executemany(
            "INSERT INTO linhas (coleta_id, mes, funcao, orgao, programa, acao, elemento, "
            "credor, empenhado, liquidado, pago) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            [(coleta_id, mes, *(getattr(l, c) for c in _COLUNAS)) for l in linhas])
    return coleta_id


def registrar_erro(conexao, data_hora, exercicio, mes, mensagem) -> int:
    with conexao:
        cursor = conexao.execute(
            "INSERT INTO coletas (data_hora, exercicio, mes, hash_conteudo, n_linhas, status, "
            "mensagem) VALUES (?,?,?,NULL,0,?,?)",
            (data_hora, exercicio, mes, STATUS_ERRO, mensagem))
    return cursor.lastrowid


def registrar_confirmacao(conexao, data_hora, exercicio, mes, hash_conteudo=None) -> int:
    """Registra que a coleta do mês funcionou mas nada mudou (marca a data da verificação)."""
    with conexao:
        cursor = conexao.execute(
            "INSERT INTO coletas (data_hora, exercicio, mes, hash_conteudo, n_linhas, status, "
            "mensagem) VALUES (?,?,?,?,0,?,?)",
            (data_hora, exercicio, mes, hash_conteudo, STATUS_CONFIRMADO, "sem alteração"))
    return cursor.lastrowid


def linhas_da_coleta(conexao, coleta_id: int) -> list:
    consulta = conexao.execute(
        f"SELECT {', '.join(_COLUNAS)} FROM linhas WHERE coleta_id=? ORDER BY rowid",
        (coleta_id,))
    return [Linha(**dict(r)) for r in consulta.fetchall()]


def snapshots_atuais(conexao) -> list:
    """Último snapshot ok de cada (exercício, mês), em ordem cronológica."""
    return conexao.execute(
        "SELECT c.* FROM coletas c WHERE c.status=? AND c.id = ("
        " SELECT MAX(id) FROM coletas WHERE exercicio=c.exercicio AND mes=c.mes AND status=?)"
        " ORDER BY c.exercicio, c.mes", (STATUS_OK, STATUS_OK)).fetchall()


def registrar_execucao(conexao, data_hora, modo, ok, mensagem="") -> int:
    """Resultado de uma execução do coletor (alimenta o status do painel)."""
    with conexao:
        cursor = conexao.execute(
            "INSERT INTO execucoes (data_hora, modo, ok, mensagem) VALUES (?,?,?,?)",
            (data_hora, modo, 1 if ok else 0, mensagem))
    return cursor.lastrowid


def ultima_execucao(conexao):
    return conexao.execute("SELECT * FROM execucoes ORDER BY id DESC LIMIT 1").fetchone()


def ultima_coleta_bem_sucedida(conexao, exercicio: int):
    """Data/hora da última coleta (ok ou confirmada) do exercício, ou None."""
    linha = conexao.execute(
        "SELECT MAX(data_hora) FROM coletas WHERE exercicio=? AND status IN (?,?)",
        (exercicio, STATUS_OK, STATUS_CONFIRMADO)).fetchone()
    return linha[0] if linha else None


def snapshots_do_exercicio(conexao, exercicio: int) -> list:
    """Todos os snapshots ok do exercício, em ordem cronológica de gravação."""
    return conexao.execute(
        "SELECT * FROM coletas WHERE exercicio=? AND status=? ORDER BY id",
        (exercicio, STATUS_OK)).fetchall()


def compactar(conexao, agora):
    """Descarta histórico vencido em uma transação e recupera o espaço após o commit."""
    inicio = conexao.total_changes
    with conexao:
        for prefixo in ("", "qdd_"):
            tabela = prefixo + "coletas"
            ultimos = f"SELECT MAX(id) FROM {tabela} WHERE status='ok' GROUP BY exercicio, mes"
            if not prefixo:
                conexao.execute(f"UPDATE coletas SET json_bruto=NULL WHERE json_bruto IS NOT NULL "
                                f"AND id NOT IN ({ultimos})")
            antigos = f"""SELECT id FROM {tabela} WHERE status='ok' AND data_hora < datetime(?, '-10 days')
                          AND id NOT IN ({ultimos}) AND id NOT IN (
                            SELECT MAX(id) FROM {tabela} WHERE status='ok' AND data_hora < datetime(?, '-10 days')
                            GROUP BY exercicio, mes)"""
            conexao.execute(f"DELETE FROM {prefixo}linhas WHERE coleta_id IN ({antigos})", (agora, agora))
            conexao.execute(f"DELETE FROM {tabela} WHERE id IN ({antigos})", (agora, agora))
            conexao.execute(f"""DELETE FROM {tabela} WHERE status IN ('erro','confirmado')
                AND data_hora < datetime(?, '-60 days') AND id NOT IN (
                SELECT MAX(id) FROM {tabela} WHERE status='confirmado' GROUP BY exercicio, mes)""", (agora,))
        conexao.execute("DELETE FROM execucoes WHERE data_hora < datetime(?, '-60 days')", (agora,))
    if conexao.total_changes > inicio:
        conexao.execute("VACUUM")
