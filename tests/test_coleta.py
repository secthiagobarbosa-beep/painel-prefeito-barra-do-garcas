"""Coleta de despesas: modos rápido/completo, deduplicação, rejeição de respostas suspeitas e o
fluxo completo de coletar.executar com rede simulada."""
import json
import shutil
import tempfile
import unittest
from argparse import Namespace
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from unittest import mock

from tests.comum import FIXTURES, RAIZ, carregar_fixture, linha

import coletar
from monitor_prefeito import coleta, dados_painel, parser, qdd_coleta, storage

FIXTURE = FIXTURES / "todos_orgaos_2026_12.json"


class TestMeses(unittest.TestCase):
    def test_rapido_mes_atual_e_anterior(self):
        hoje = datetime(2026, 12, 10)
        self.assertEqual(coleta.resolver_meses("rapido", None, 2026, hoje),
                         [(2026, 12), (2026, 11)])

    def test_completo_todos_os_meses_ate_o_atual(self):
        self.assertEqual([m for _, m in coleta.resolver_meses(
            "completo", None, 2026, datetime(2026, 4, 1))], [1, 2, 3, 4])
        passado = coleta.resolver_meses("completo", None, 2025, datetime(2026, 4, 1))
        self.assertEqual(len(passado), 12)
        self.assertTrue(all(e == 2025 for e, _ in passado))

    def test_meses_explicitos_e_invalidos(self):
        hoje = datetime(2026, 12, 10)
        self.assertEqual(coleta.resolver_meses("rapido", "12, 10", 2026, hoje),
                         [(2026, 12), (2026, 10)])
        with self.assertRaises(ValueError):
            coleta.resolver_meses("rapido", "13", 2026, hoje)
        with self.assertRaises(ValueError):
            coleta.resolver_meses("rapido", None, 2027, hoje)

    def test_virada_de_ano_rapido_ate_15_de_janeiro(self):
        self.assertEqual(coleta.resolver_meses("rapido", None, 2027, datetime(2027, 1, 5)),
                         [(2027, 1), (2026, 12)])
        self.assertEqual(coleta.resolver_meses("rapido", None, 2027, datetime(2027, 1, 15))[1],
                         (2026, 12))
        self.assertEqual(coleta.resolver_meses("rapido", None, 2027, datetime(2027, 1, 16)),
                         [(2027, 1)])

    def test_virada_de_ano_completo_em_janeiro(self):
        self.assertEqual(coleta.resolver_meses("completo", None, 2027, datetime(2027, 1, 20)),
                         [(2026, 11), (2026, 12), (2027, 1)])
        self.assertEqual(coleta.resolver_meses("completo", None, 2027, datetime(2027, 2, 1)),
                         [(2027, 1), (2027, 2)])

    def test_qdd_extra_na_virada(self):
        self.assertEqual(coleta.exercicios_qdd_extra(2027, datetime(2027, 1, 10)), [2026])
        self.assertEqual(coleta.exercicios_qdd_extra(2027, datetime(2027, 1, 16)), [])
        self.assertEqual(coleta.exercicios_qdd_extra(2026, datetime(2026, 12, 1)), [])


class TestColetarMes(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.conexao = storage.abrir(Path(self.pasta.name) / "m.db")
        self.config = {"pausa_entre_chamadas_s": 0}

    def tearDown(self):
        self.conexao.close()
        self.pasta.cleanup()

    def coletar(self, arquivo=FIXTURE, agora="2026-12-10 10:00:00"):
        return coleta.coletar_mes(self.conexao, self.config, 2026, 12, agora, str(arquivo))

    def test_primeira_resposta_truncada(self):
        dados = carregar_fixture("todos_orgaos_2026_12.json")[:495]
        self.assertTrue(any("DESPESAS" in aviso for aviso in parser.interpretar(dados).avisos))
        with self.assertRaises(coleta.ErroColeta):
            self.coletar(self._arquivo(dados, "parcial.json"))
        self.assertIsNone(storage.ultimo_snapshot(self.conexao, 2026, 12))

    def test_primeira_e_inalterada(self):
        self.assertEqual(self.coletar()[0], "primeira")
        self.assertEqual(self.coletar(agora="2026-12-10 10:30:00")[0], "inalterado")
        status = [r[0] for r in self.conexao.execute("SELECT status FROM coletas ORDER BY id")]
        self.assertEqual(status, ["ok", "confirmado"])

    def test_alterada_gera_novo_snapshot_e_mudancas(self):
        self.coletar()
        original = parser.interpretar(carregar_fixture("todos_orgaos_2026_12.json"))
        modificadas = list(original.linhas)
        modificadas[0] = replace(modificadas[0], pago=modificadas[0].pago + 10)
        falso = parser.ResultadoParse(tuple(modificadas), original.orgaos, ())
        with mock.patch.object(coleta.parser, "interpretar", return_value=falso):
            situacao, mudancas = self.coletar(agora="2026-12-10 11:00:00")
        self.assertEqual(situacao, "alterado")
        self.assertEqual(len(mudancas), 1)
        self.assertEqual(mudancas[0].deltas, (0.0, 0.0, 10.0))

    def test_todos_os_orgaos_sao_gravados(self):
        self.coletar()
        snapshot = storage.ultimo_snapshot(self.conexao, 2026, 12)
        linhas = storage.linhas_da_coleta(self.conexao, snapshot["id"])
        self.assertEqual(len({l.orgao_codigo for l in linhas}), 15)

    def test_resposta_vazia_com_base_anterior_e_rejeitada(self):
        self.coletar()
        vazio = Path(self.pasta.name) / "vazio.json"
        vazio.write_text("[]", encoding="utf-8")
        with self.assertRaises(coleta.ErroColeta):
            self.coletar(vazio, "2026-12-10 11:00:00")

    def test_resposta_parcial_perdendo_orgaos_e_rejeitada(self):
        self.coletar()
        dados = carregar_fixture("todos_orgaos_2026_12.json")
        resultado = parser.interpretar(dados)
        so_um = [l for l in resultado.linhas if l.orgao_codigo == "07"]
        with self.assertRaises(coleta.ErroColeta):
            coleta._validar_cobertura(
                so_um, storage.linhas_da_coleta(
                    self.conexao, storage.ultimo_snapshot(self.conexao, 2026, 12)["id"]))

    def test_perder_um_unico_orgao_ja_e_rejeitado(self):
        antes = [linha("A", orgao="07 - X"), linha("B", orgao="13 - Y")]
        with self.assertRaises(coleta.ErroColeta):
            coleta._validar_cobertura([linha("A", orgao="07 - X")], antes)
        coleta._validar_cobertura(antes, antes[:1])  # ganhar órgãos é aceito

    def _arquivo(self, itens, nome):
        caminho = Path(self.pasta.name) / nome
        caminho.write_text(json.dumps(itens), encoding="utf-8")
        return caminho

    def test_mes_observado_vazio_e_depois_com_dados_gera_movimentacoes(self):
        vazio = self._arquivo([], "vazio.json")
        self.assertEqual(self.coletar(vazio)[0], "vazio")
        self.assertEqual(self.coletar(vazio, "2026-12-10 10:30:00")[0], "inalterado")
        situacao, mudancas = self.coletar(FIXTURE, "2026-12-10 11:00:00")
        self.assertEqual(situacao, "alterado")
        self.assertGreater(len(mudancas), 100)
        self.assertTrue(all(m.tipo == "novo" for m in mudancas))
        dados = dados_painel.build_dados(self.conexao, 2026, datetime(2026, 12, 10, 12, 0))
        self.assertEqual(len(dados["movimentacoes"]), 100)
        self.assertGreater(dados["hoje"]["n_movimentos"], 100)

    def test_vazia_apos_snapshot_com_dados_continua_rejeitada(self):
        self.coletar()
        with self.assertRaises(coleta.ErroColeta):
            self.coletar(self._arquivo([], "vazio.json"), "2026-12-10 11:00:00")

    def test_mes_nunca_observado_e_linha_de_base_silenciosa(self):
        self.assertEqual(self.coletar()[0], "primeira")
        dados = dados_painel.build_dados(self.conexao, 2026, datetime(2026, 12, 10, 12, 0))
        self.assertEqual(dados["movimentacoes"], [])

    def test_resposta_com_menos_orgaos_e_registrada_como_erro_na_coleta_de_periodos(self):
        self.coletar()
        original = parser.interpretar(carregar_fixture("todos_orgaos_2026_12.json"))
        menos = tuple(l for l in original.linhas if l.orgao_codigo != "07")
        falso = parser.ResultadoParse(menos, original.orgaos, ())
        with mock.patch.object(coleta.parser, "interpretar", return_value=falso):
            _, ok, falhas = coleta.coletar_meses(
                self.conexao, self.config, [(2026, 12)], "2026-12-10 11:00:00", str(FIXTURE))
        self.assertEqual((ok, falhas), (0, ["12/2026"]))
        self.assertEqual(self.conexao.execute(
            "SELECT status FROM coletas ORDER BY id DESC LIMIT 1").fetchone()[0], "erro")
        self.assertEqual(len(storage.snapshots_do_exercicio(self.conexao, 2026)), 1)


class TestExecutar(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.raiz = Path(self.pasta.name)
        shutil.copy(RAIZ / "config.json", self.raiz / "config.json")
        self.qdd_chamadas = 0

    def tearDown(self):
        self.pasta.cleanup()

    def baixar_qdd(self, *args, **kwargs):
        self.qdd_chamadas += 1
        return (FIXTURES / "anexo11_todos_orgaos_2026_12.pdf").read_bytes()

    def args(self, **extra):
        base = dict(rapido=False, completo=False, exercicio=None, meses="12", sem_qdd=False,
                    sem_painel=False, sem_rede=str(FIXTURE))
        return Namespace(**{**base, **extra})

    def test_fluxo_sem_rede_grava_execucao_ok_e_pula_painel_sem_modelo(self):
        codigo = coletar.executar(self.args(), self.raiz, datetime(2026, 12, 10, 10, 0),
                                  self.baixar_qdd)
        self.assertEqual(codigo, 0)
        conexao = storage.abrir(self.raiz / "dados" / "monitor.db")
        try:
            self.assertEqual(storage.ultima_execucao(conexao)["ok"], 1)
        finally:
            conexao.close()
        self.assertFalse((self.raiz / "Painel do Prefeito.html").exists())

    def test_falha_na_compactacao_nao_derruba_coleta(self):
        with mock.patch.object(storage, "compactar", side_effect=RuntimeError), self.assertLogs("monitor") as logs:
            codigo = coletar.executar(self.args(), self.raiz, datetime(2026, 12, 10))
        self.assertEqual(codigo, 0)
        self.assertIn("compactar", str(logs.output))

    def test_qdd_no_rapido_so_se_mais_velho_que_3h(self):
        conexao = storage.abrir(self.raiz / "dados" / "monitor.db")
        try:
            hoje = datetime(2026, 12, 10, 10, 0)
            self.assertTrue(coleta.deve_coletar_qdd("rapido", conexao, {}, hoje, False))
            qdd_coleta.coletar_qdd(conexao, {}, 2026, 12, "2026-12-10 09:00:00",
                                   pdf=(FIXTURES / "anexo11_todos_orgaos_2026_12.pdf").read_bytes())
            self.assertFalse(coleta.deve_coletar_qdd("rapido", conexao, {}, hoje, False))
            self.assertTrue(coleta.deve_coletar_qdd("completo", conexao, {}, hoje, False))
            self.assertFalse(coleta.deve_coletar_qdd("completo", conexao, {}, hoje, True))
            self.assertTrue(coleta.deve_coletar_qdd(
                "rapido", conexao, {}, datetime(2026, 12, 10, 12, 0), False))
        finally:
            conexao.close()

    def test_falha_total_retorna_2_e_registra_execucao_com_falha(self):
        codigo = coletar.executar(self.args(sem_rede=str(self.raiz / "nao_existe.json")),
                                  self.raiz, datetime(2026, 12, 10, 10, 0), self.baixar_qdd)
        self.assertEqual(codigo, 2)
        conexao = storage.abrir(self.raiz / "dados" / "monitor.db")
        try:
            self.assertEqual(storage.ultima_execucao(conexao)["ok"], 0)
        finally:
            conexao.close()

    def test_gera_painel_quando_ha_modelo(self):
        (self.raiz / "painel").mkdir()
        (self.raiz / "painel" / "template.html").write_text(
            "<html><script id='dados' type='application/json'>/*__DADOS__*/</script></html>",
            encoding="utf-8")
        coletar.executar(self.args(), self.raiz, datetime(2026, 12, 10, 10, 0), self.baixar_qdd)
        saida = self.raiz / "Painel do Prefeito.html"
        self.assertTrue(saida.exists())
        self.assertIn('"versao":1', saida.read_text(encoding="utf-8"))

    def test_falha_ao_gerar_painel_nao_derruba_coleta(self):
        (self.raiz / "painel").mkdir()
        (self.raiz / "painel" / "template.html").write_text("sem marcador", encoding="utf-8")
        codigo = coletar.executar(self.args(), self.raiz, datetime(2026, 12, 10, 10, 0),
                                  self.baixar_qdd)
        self.assertEqual(codigo, 0)


if __name__ == "__main__":
    unittest.main()
