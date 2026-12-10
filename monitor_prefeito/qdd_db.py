"""QDD: persistência no SQLite (tabelas qdd_*), com deduplicação por hash do conteúdo."""
import hashlib
import json
import sqlite3
from datetime import datetime

from .qdd_pdf import CAMPOS_LINHA, COLUNAS_VALOR

STATUS_OK, STATUS_ERRO, STATUS_CONFIRMADO = "ok", "erro", "confirmado"
_ESQUEMA = f"""
CREATE TABLE IF NOT EXISTS qdd_coletas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    data_hora TEXT NOT NULL,
    exercicio INTEGER NOT NULL,
    mes INTEGER NOT NULL,
    hash TEXT,
    status TEXT NOT NULL,
    mensagem TEXT
);
CREATE INDEX IF NOT EXISTS ix_qdd_coletas_em ON qdd_coletas (exercicio, mes, status, id);
CREATE TABLE IF NOT EXISTS qdd_linhas (
    coleta_id INTEGER NOT NULL REFERENCES qdd_coletas(id),
    {", ".join(f"{c} {'REAL' if c in COLUNAS_VALOR else 'TEXT'}" for c in CAMPOS_LINHA)}
);
CREATE INDEX IF NOT EXISTS ix_qdd_linhas_coleta ON qdd_linhas (coleta_id);
"""


def criar_tabelas(conexao) -> None:
    conexao.executescript(_ESQUEMA)


def calcular_hash(linhas: list) -> str:
    """Hash do conteúdo, independente da ordem das linhas."""
    canonico = sorted([str(l[c]) if c not in COLUNAS_VALOR else round(l[c], 2)
                       for c in CAMPOS_LINHA] for l in linhas)
    texto = json.dumps(canonico, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def ultimo_snapshot(conexao, exercicio: int, mes: int):
    return conexao.execute(
        "SELECT * FROM qdd_coletas WHERE exercicio=? AND mes=? AND status=? "
        "ORDER BY id DESC LIMIT 1", (exercicio, mes, STATUS_OK)).fetchone()


def ultimo_snapshot_geral(conexao, exercicio=None):
    """Snapshot ok mais recente em ordem (exercício, mês, id), opcionalmente de um exercício."""
    filtro, parametros = ("AND exercicio=?", (exercicio,)) if exercicio else ("", ())
    return conexao.execute(
        f"SELECT * FROM qdd_coletas WHERE status=? {filtro} "
        "ORDER BY exercicio DESC, mes DESC, id DESC LIMIT 1", (STATUS_OK, *parametros)).fetchone()


def linhas_da_coleta(conexao, coleta_id: int) -> list:
    consulta = conexao.execute(
        f"SELECT {', '.join(CAMPOS_LINHA)} FROM qdd_linhas WHERE coleta_id=? ORDER BY rowid",
        (coleta_id,))
    return [dict(r) for r in consulta.fetchall()]


def _inserir_coleta(conexao, data_hora, exercicio, mes, hash_, status, mensagem) -> int:
    return conexao.execute(
        "INSERT INTO qdd_coletas (data_hora, exercicio, mes, hash, status, mensagem) "
        "VALUES (?,?,?,?,?,?)",
        (data_hora, exercicio, mes, hash_, status, mensagem)).lastrowid


def registrar_coleta(conexao, data_hora, exercicio, mes, linhas, mensagem=""):
    """Grava um snapshot só se o conteúdo mudou. Devolve ('primeira'|'alterado'|'inalterado', id)."""
    novo_hash = calcular_hash(linhas)
    anterior = ultimo_snapshot(conexao, exercicio, mes)
    with conexao:
        if anterior is not None and anterior["hash"] == novo_hash:
            return "inalterado", _inserir_coleta(conexao, data_hora, exercicio, mes, novo_hash,
                                                 STATUS_CONFIRMADO, "sem alteração")
        coleta_id = _inserir_coleta(conexao, data_hora, exercicio, mes, novo_hash, STATUS_OK,
                                    mensagem)
        marcadores = ",".join("?" * (len(CAMPOS_LINHA) + 1))
        conexao.executemany(
            f"INSERT INTO qdd_linhas (coleta_id, {', '.join(CAMPOS_LINHA)}) VALUES ({marcadores})",
            [(coleta_id, *(l[c] for c in CAMPOS_LINHA)) for l in linhas])
    return ("primeira" if anterior is None else "alterado"), coleta_id


def registrar_erro(conexao, data_hora, exercicio, mes, mensagem) -> int:
    with conexao:
        return _inserir_coleta(conexao, data_hora, exercicio, mes, None, STATUS_ERRO, mensagem)


def ultima_verificacao(conexao, exercicio=None):
    """datetime da última TENTATIVA do QDD (ok, confirmado ou erro) ou None. Contar o erro
    evita refazer a cada execução um download que está sendo rejeitado."""
    filtro, parametros = ("AND exercicio=?", (exercicio,)) if exercicio else ("", ())
    linha = conexao.execute(
        f"SELECT MAX(data_hora) FROM qdd_coletas WHERE status IN (?,?,?) {filtro}",
        (STATUS_OK, STATUS_CONFIRMADO, STATUS_ERRO, *parametros)).fetchone()
    return datetime.strptime(linha[0], "%Y-%m-%d %H:%M:%S") if linha and linha[0] else None
