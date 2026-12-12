"""build_dados: forma do contrato (CONTRATO_DADOS.md), agregação por órgão, QDD, movimentações."""
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from tests.comum import linha

from monitor_prefeito import dados_painel, qdd_db, storage

SAUDE = "07 - SECRETARIA MUNICIPAL DE SAÚDE"
URBANO = "13 - SECRETARIA MUNICIPAL DE DESENVOLVIMENTO URBANO E SUSTENTÁVEL"
AGORA = datetime(2026, 12, 10, 13, 5, 0)

NUMERO = (int, float)
TRIO = {"empenhado": NUMERO, "liquidado": NUMERO, "pago": NUMERO}
MES = {"mes": int, **TRIO}
ACAO = {"nome": str, **TRIO, "autorizado": (*NUMERO, type(None)), "saldo_dotacao": (*NUMERO, type(None))}
OPC = (*NUMERO, type(None))
SECRETARIA = {
    "codigo": str, "nome": str, "nome_curto": str, **TRIO, "autorizado": OPC,
    "saldo_dotacao": OPC, "pct_dotacao_usada": OPC, "hoje": TRIO, "meses": [MES],
    "maiores_credores": [{"nome": str, **TRIO}], "acoes": [ACAO]}
CONTRATO = {
    "versao": int, "gerado_em": str, "dados_do_portal_em": (str, type(None)), "exercicio": int,
    "mes_atual": int, "status": {"ok": bool, "mensagem": str, "info": str, "meses_pendentes": [int]},
    "totais": {"empenhado": NUMERO, "liquidado": NUMERO, "pago": NUMERO, "autorizado": OPC,
               "saldo_dotacao": OPC, "pct_pago_sobre_empenhado": NUMERO,
               "qdd_posicao": (str, type(None))},
    "hoje": {**TRIO, "data": str, "n_movimentos": int}, "meses": [MES], "secretarias": [SECRETARIA],
    "movimentacoes": [{"quando": str, "secretaria_codigo": str, "secretaria": str,
                       "credor": str, "tipo": str, "estagio": str, "valor": NUMERO, "mes": int}],
    "alertas": [{"secretaria_codigo": str, "secretaria": str, "nivel": str, "texto": str}],
}


def conferir(testcase, valor, modelo, caminho="dados"):
    """Confere recursivamente chaves (exatas) e tipos contra o modelo."""
    if isinstance(modelo, dict):
        testcase.assertIsInstance(valor, dict, caminho)
        testcase.assertEqual(set(valor), set(modelo), f"chaves de {caminho}")
        for chave, sub in modelo.items():
            conferir(testcase, valor[chave], sub, f"{caminho}.{chave}")
    elif isinstance(modelo, list):
        testcase.assertIsInstance(valor, list, caminho)
        for i, item in enumerate(valor):
            conferir(testcase, item, modelo[0], f"{caminho}[{i}]")
    else:
        testcase.assertIsInstance(valor, modelo, f"{caminho}={valor!r}")
        if modelo is int or modelo == (int,):
            testcase.assertNotIsInstance(valor, bool, caminho)


def qdd_linha(orgao, acao, autorizado, realizado, nome="NOME DO ORGAO"):
    base = {c: 0.0 for c in dados_painel.qdd_pdf.COLUNAS_VALOR}
    base.update(autorizado_total=autorizado, realizado_total=realizado,
                saldo=autorizado - realizado)
    return {"orgao_codigo": orgao, "orgao_nome": nome, "unidade_codigo": "001",
            "unidade_nome": "U", "funcao": "15", "subfuncao": "122", "programa": "0116",
            "acao": acao, "elemento": "3390390000", "fonte": "15000000000",
            "codigo_completo": f"15.122.0116.{acao}-3390390000-15000000000", "titulo": "T",
            **base}


class BaseBanco(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.conexao = storage.abrir(Path(self.pasta.name) / "m.db")

    def tearDown(self):
        self.conexao.close()
        self.pasta.cleanup()

    def snapshot(self, data_hora, mes, linhas, exercicio=2026):
        return storage.registrar_snapshot(self.conexao, data_hora, exercicio, mes, linhas, "[]")


class TestBancoVazio(BaseBanco):
    def test_contrato_com_banco_vazio(self):
        dados = dados_painel.build_dados(self.conexao, 2026, AGORA)
        conferir(self, dados, CONTRATO)
        self.assertFalse(dados["status"]["ok"])
        self.assertEqual(dados["secretarias"], [])
        self.assertEqual(len(dados["meses"]), 12)
        self.assertIsNone(dados["dados_do_portal_em"])


class TestAgregacao(BaseBanco):
    def setUp(self):
        super().setUp()
        self.snapshot("2026-11-30 10:00:00", 11, [linha("A", 100, 100, 100, orgao=SAUDE)])
        self.snapshot("2026-12-01 08:00:00", 12, [
            linha("ENERGISA", 1000, 800, 500, orgao=SAUDE, funcao="10 - SAÚDE",
                  acao="2451 - MANUTENÇÃO"),
            linha("ENERGISA", 200, 0, 0, orgao=SAUDE, funcao="04 - ADMINISTRAÇÃO",
                  acao="2451 - MANUTENÇÃO"),  # mesma órgão sob outra função: soma
            linha("OBRAS LTDA", 300, 300, 300, orgao=URBANO, acao="1254 - PAVIMENTAÇÃO"),
        ])
        storage.registrar_confirmacao(self.conexao, "2026-12-10 13:00:00", 2026, 12)
        storage.registrar_execucao(self.conexao, "2026-12-10 13:00:00", "rapido", True)

    def dados(self):
        return dados_painel.build_dados(self.conexao, 2026, AGORA)

    def test_forma_do_contrato(self):
        conferir(self, self.dados(), CONTRATO)

    def test_soma_por_orgao_entre_funcoes_e_ordenacao(self):
        secretarias = self.dados()["secretarias"]
        self.assertEqual([s["codigo"] for s in secretarias], ["07", "13"])
        saude = secretarias[0]
        self.assertEqual((saude["empenhado"], saude["liquidado"], saude["pago"]),
                         (1300.0, 900.0, 600.0))  # nov (100/100/100) + dez (1200/800/500)
        self.assertEqual(saude["nome_curto"], "Saúde")
        self.assertEqual(saude["nome"], "SECRETARIA MUNICIPAL DE SAÚDE")

    def test_meses_e_totais(self):
        dados = self.dados()
        meses = {m["mes"]: m for m in dados["meses"]}
        self.assertEqual(meses[12]["empenhado"], 1500.0)
        self.assertEqual(meses[11]["empenhado"], 100.0)
        self.assertEqual(meses[1]["empenhado"], 0.0)
        self.assertEqual(dados["totais"]["empenhado"], 1600.0)
        self.assertEqual(dados["totais"]["pct_pago_sobre_empenhado"], round(900 / 1600 * 100, 1))
        self.assertEqual(dados["mes_atual"], 12)
        self.assertEqual(dados["dados_do_portal_em"], "2026-12-10T13:00:00")

    def test_credores_e_acoes(self):
        saude = self.dados()["secretarias"][0]
        self.assertEqual(saude["maiores_credores"][0]["nome"], "ENERGISA")
        acoes = {a["nome"]: a for a in saude["acoes"]}
        self.assertEqual(acoes["2451 - MANUTENÇÃO"]["empenhado"], 1200.0)
        self.assertIsNone(acoes["2451 - MANUTENÇÃO"]["autorizado"])

    def test_sem_qdd_campos_nulos(self):
        dados = self.dados()
        self.assertIsNone(dados["totais"]["autorizado"])
        self.assertIsNone(dados["totais"]["qdd_posicao"])
        self.assertIsNone(dados["secretarias"][0]["pct_dotacao_usada"])
        self.assertEqual(dados["alertas"], [])

    def test_status_ok_e_falha(self):
        self.assertEqual(self.dados()["status"]["meses_pendentes"], list(range(1, 11)))
        for mes in range(1, 11):
            self.snapshot("2026-12-10 13:00:00", mes, [])
        self.assertTrue(self.dados()["status"]["ok"])
        for mes in (11, 12):
            storage.registrar_erro(self.conexao, "2026-12-10 13:05:00", 2026, mes, "TimeoutError")
        status = self.dados()["status"]
        self.assertFalse(status["ok"])
        self.assertEqual(status["meses_pendentes"], [11, 12])
        self.assertIn("novembro e dezembro", status["mensagem"])
        self.assertNotIn("TimeoutError", status["mensagem"])
        self.assertEqual(self.dados()["hoje"]["data"], "2026-12-10")

    def test_dados_antigos_marcam_status(self):
        dados = dados_painel.build_dados(self.conexao, 2026, datetime(2026, 12, 20, 9, 0, 0))
        self.assertFalse(dados["status"]["ok"])
        self.assertIn("desatualizados", dados["status"]["mensagem"])

    def test_top_10_limita_credores(self):
        self.snapshot("2026-12-10 09:00:00", 12, [
            linha(f"C{i:02d}", 10 + i, 10, 10 + i, orgao=SAUDE) for i in range(15)])
        saude = self.dados()["secretarias"][0]
        self.assertEqual(len(saude["maiores_credores"]), 10)
        pagos = [c["pago"] for c in saude["maiores_credores"]]
        self.assertEqual(pagos, sorted(pagos, reverse=True))


class TestViradaDeAno(BaseBanco):
    def test_sem_dados_do_ano_novo_mostra_o_anterior_com_aviso(self):
        self.snapshot("2026-12-31 20:00:00", 12, [linha("A", 100, 0, 0, orgao=SAUDE)], 2026)
        storage.registrar_snapshot(self.conexao, "2027-01-02 08:00:00", 2027, 1, [], "[]", "vazio")
        dados = dados_painel.build_dados(self.conexao, 2027, datetime(2027, 1, 2, 9, 0))
        conferir(self, dados, CONTRATO)
        self.assertEqual(dados["exercicio"], 2026)
        self.assertIn("incompleto", dados["status"]["mensagem"])
        self.assertEqual(dados["status"]["info"],
                         "Mostrando 2026 — os dados de 2027 ainda não foram publicados no portal")

    def test_com_dados_do_ano_novo_nao_ha_aviso(self):
        self.snapshot("2026-12-31 20:00:00", 12, [linha("A", 100, 0, 0, orgao=SAUDE)], 2026)
        self.snapshot("2027-01-05 08:00:00", 1, [linha("A", 5, 0, 0, orgao=SAUDE)], 2027)
        dados = dados_painel.build_dados(self.conexao, 2027, datetime(2027, 1, 5, 9, 0))
        self.assertEqual(dados["exercicio"], 2027)
        self.assertNotIn("Mostrando", dados["status"]["mensagem"])


class TestQdd(BaseBanco):
    def setUp(self):
        super().setUp()
        self.snapshot("2026-12-10 08:00:00", 12, [
            linha("A", 950, 0, 0, orgao=SAUDE, acao="2451 - MANUTENÇÃO"),
            linha("B", 100, 0, 0, orgao=URBANO, acao="1254 - PAVIMENTAÇÃO")])
        storage.registrar_execucao(self.conexao, "2026-12-10 13:00:00", "completo", True)
        qdd_db.registrar_coleta(self.conexao, "2026-12-10 13:00:00", 2026, 12, [
            qdd_linha("07", "2451", 600.0, 570.0), qdd_linha("07", "2451", 400.0, 380.0),
            qdd_linha("13", "1254", 1000.0, 600.0),
            qdd_linha("14", "2001", 500.0, 0.0, nome="CONTROLADORIA GERAL MUNICIPAL"),
        ])

    def test_autorizado_saldo_pct_e_alertas(self):
        dados = dados_painel.build_dados(self.conexao, 2026, AGORA)
        conferir(self, dados, CONTRATO)
        por_codigo = {s["codigo"]: s for s in dados["secretarias"]}
        saude = por_codigo["07"]
        self.assertEqual((saude["autorizado"], saude["saldo_dotacao"]), (1000.0, 50.0))
        self.assertEqual(saude["pct_dotacao_usada"], 95.0)
        self.assertEqual(saude["acoes"][0]["autorizado"], 1000.0)
        self.assertEqual(dados["totais"]["autorizado"], 2500.0)
        self.assertEqual(dados["totais"]["saldo_dotacao"], 2500.0 - 1550.0)
        self.assertEqual(dados["totais"]["qdd_posicao"], "dezembro/2026")
        niveis = {a["secretaria_codigo"]: a["nivel"] for a in dados["alertas"]}
        self.assertEqual(niveis, {"07": "atencao"})

    def test_nivel_critico_a_partir_de_98_por_cento(self):
        qdd_db.registrar_coleta(self.conexao, "2026-12-10 14:00:00", 2026, 12,
                                [qdd_linha("07", "2451", 1000.0, 985.0)])
        dados = dados_painel.build_dados(self.conexao, 2026, AGORA)
        self.assertEqual([(a["secretaria_codigo"], a["nivel"]) for a in dados["alertas"]],
                         [("07", "critico")])
        self.assertIn("98,5%", dados["alertas"][0]["texto"])

    def test_orgao_so_do_qdd_aparece_com_zeros(self):
        dados = dados_painel.build_dados(self.conexao, 2026, AGORA)
        controladoria = next(s for s in dados["secretarias"] if s["codigo"] == "14")
        self.assertEqual(controladoria["empenhado"], 0.0)
        self.assertEqual(controladoria["autorizado"], 500.0)
        self.assertEqual(controladoria["nome_curto"], "Controladoria Geral Municipal")


class TestMovimentacoes(BaseBanco):
    def test_primeira_coleta_e_linha_de_base(self):
        self.snapshot("2026-12-10 08:00:00", 12, [linha("A", 100, 0, 0, orgao=SAUDE)])
        dados = dados_painel.build_dados(self.conexao, 2026, AGORA)
        self.assertEqual(dados["movimentacoes"], [])
        self.assertEqual(dados["hoje"]["n_movimentos"], 0)

    def test_diferenca_entre_coletas_consecutivas_e_hoje(self):
        self.snapshot("2026-12-09 08:00:00", 12, [linha("A", 100, 50, 0, orgao=SAUDE)])
        self.snapshot("2026-12-09 12:00:00", 12, [linha("A", 100, 50, 20, orgao=SAUDE)])
        self.snapshot("2026-12-10 08:00:00", 12, [linha("A", 130, 50, 20, orgao=SAUDE)])
        self.snapshot("2026-12-10 12:00:00", 12, [linha("A", 100, 50, 20, orgao=SAUDE)])  # anula 30
        dados = dados_painel.build_dados(self.conexao, 2026, AGORA)
        conferir(self, dados, CONTRATO)
        tipos = [(m["quando"], m["tipo"], m["valor"]) for m in dados["movimentacoes"]]
        self.assertEqual(tipos, [("2026-12-10T12:00:00", "anulacao", 30.0),
                                 ("2026-12-10T08:00:00", "empenho", 30.0),
                                 ("2026-12-09T12:00:00", "pagamento", 20.0)])
        self.assertEqual(dados["hoje"], {"data": "2026-12-10", "empenhado": 30.0, "liquidado": 0.0, "pago": 0.0,
                                         "n_movimentos": 2})
        self.assertEqual(dados["secretarias"][0]["hoje"]["empenhado"], 30.0)

    def test_resumo_do_dia_usa_a_data_da_ultima_conferencia(self):
        self.snapshot("2026-12-11 08:00:00", 12, [linha("A", 10, 0, 0)])
        self.snapshot("2026-12-11 19:00:00", 12, [linha("A", 40, 0, 0)])
        dados = dados_painel.build_dados(self.conexao, 2026, datetime(2026, 12, 12, 9, 0))
        self.assertEqual(dados["hoje"]["data"], "2026-12-11")
        self.assertEqual(dados["hoje"]["empenhado"], 30.0)

    def test_pares_nao_cruzam_meses(self):
        self.snapshot("2026-12-10 08:00:00", 11, [linha("A", 100, 0, 0, orgao=SAUDE)])
        self.snapshot("2026-12-10 09:00:00", 12, [linha("A", 900, 0, 0, orgao=SAUDE)])
        self.assertEqual(dados_painel.build_dados(self.conexao, 2026, AGORA)["movimentacoes"], [])

    def test_limite_de_100_movimentacoes_mais_recentes_primeiro(self):
        self.snapshot("2026-12-08 08:00:00", 12, [])
        self.snapshot("2026-12-09 08:00:00", 12, [
            linha(f"C{i:03d}", 10, 0, 0, orgao=SAUDE) for i in range(150)])
        dados = dados_painel.build_dados(self.conexao, 2026, AGORA)
        self.assertEqual(len(dados["movimentacoes"]), 100)


if __name__ == "__main__":
    unittest.main()
