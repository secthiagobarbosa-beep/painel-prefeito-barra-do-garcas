"""Regressões de retenção, compatibilidade do banco e falhas do portal."""
import os
import sqlite3
import unittest
from datetime import datetime
from unittest import mock
from urllib.error import HTTPError

from monitor_prefeito import api, coleta, cripto, dados_painel, diff, qdd_coleta, qdd_db, storage
from tests.comum import linha
from tests.test_dados_painel import BaseBanco, qdd_linha


class TestRetencao(BaseBanco):
    def test_preserva_totais_movimentos_e_base_de_cada_mes(self):
        agora = datetime(2026, 12, 20, 12)
        datas = ["2026-09-01", "2026-12-09", "2026-12-10", "2026-12-20"]
        for mes in (11, 12):
            for i, dia in enumerate(datas, 1):
                data = dia + " 12:00:00"
                self.snapshot(data, mes, [linha("A", i * mes)])
                dotacao = qdd_linha("07", "1234", 100, i)
                qdd_db.registrar_coleta(self.conexao, data, 2026, mes, [dotacao])
                if i == 1:
                    for _ in range(2):
                        storage.registrar_confirmacao(self.conexao, data, 2026, mes)
                        qdd_db.registrar_coleta(self.conexao, data, 2026, mes, [dotacao])
                    storage.registrar_erro(self.conexao, data, 2026, mes, "erro")
                    qdd_db.registrar_erro(self.conexao, data, 2026, mes, "erro")
        storage.registrar_execucao(self.conexao, "2026-09-01", "rapido", True)
        antes = dados_painel.build_dados(self.conexao, 2026, agora)
        storage.compactar(self.conexao, str(agora))
        depois = dados_painel.build_dados(self.conexao, 2026, agora)
        self.assertEqual(antes["totais"], depois["totais"])
        janela = [m for m in antes["movimentacoes"] if m["quando"] >= "2026-12-10T12:00"]
        self.assertEqual(janela, depois["movimentacoes"])
        self.assertEqual(len(janela), 4)
        for prefixo in ("", "qdd_"):
            tabela = prefixo + "coletas"
            contagens = dict(self.conexao.execute(f"SELECT status, COUNT(*) FROM {tabela} GROUP BY status"))
            self.assertEqual(contagens, {"ok": 6, "confirmado": 2})
            self.assertEqual(self.conexao.execute(f"SELECT COUNT(*) FROM {prefixo}linhas").fetchone()[0], 6)
        brutos = list(self.conexao.execute("SELECT data_hora FROM coletas WHERE json_bruto IS NOT NULL"))
        self.assertEqual([r[0][:10] for r in brutos], [datas[-1]] * 2)
        self.assertIsNone(storage.ultima_execucao(self.conexao))

    def test_falha_desfaz_remocoes_das_duas_tabelas(self):
        for dia in ("01", "02", "03"):
            self.snapshot(f"2026-10-{dia} 12:00:00", 10, [linha("A", int(dia))])
        self.conexao.execute("INSERT INTO execucoes(data_hora, modo, ok) VALUES('2026-01-01','rapido',1)")
        self.conexao.commit()
        self.conexao.execute("CREATE TRIGGER falhar BEFORE DELETE ON execucoes BEGIN "
                             "SELECT RAISE(ABORT, 'falha simulada'); END")
        with self.assertRaises(sqlite3.Error):
            storage.compactar(self.conexao, "2026-12-20")
        self.assertEqual(self.conexao.execute("SELECT COUNT(json_bruto) FROM coletas").fetchone()[0], 3)
        self.assertEqual(self.conexao.execute("SELECT COUNT(*) FROM linhas").fetchone()[0], 3)


class TestFormato(unittest.TestCase):
    def test_compressao_compatibilidade_e_aad(self):
        chave, nonce, dados = bytes(32), bytes(12), b"SQLite" * 10000
        novo = cripto.cifrar_banco(dados, chave)
        self.assertEqual(novo[:5], b"MPDB\x02")
        self.assertLess(len(novo), len(dados))
        self.assertEqual(cripto.decifrar_banco(novo, chave), dados)
        antigo = b"MPDB\x01"
        cifrado = cripto.AESGCM(cripto.chave_do_banco(chave)).encrypt(nonce, dados, antigo)
        self.assertEqual(cripto.decifrar_banco(antigo + nonce + cifrado, chave), dados)
        with self.assertRaises(cripto.ErroCripto):
            cripto.decifrar_banco(antigo + novo[5:], chave)


class TestPortal(BaseBanco):
    def test_quantidade_de_tentativas_e_esperas(self):
        for falha, esperas, classe in [
                (TimeoutError(), [20], api.PortalIndisponivel),
                (ConnectionError(), [20], api.PortalIndisponivel),
                (HTTPError("", 503, "", {}, None), [20], api.PortalIndisponivel),
                (HTTPError("", 404, "", {}, None), [20, 40], api.ErroApi),
                (ValueError(), [20, 40], api.ErroApi)]:
            with self.subTest(falha=falha):
                pedido, dormir = mock.Mock(side_effect=falha), mock.Mock()
                with self.assertRaises(classe):
                    api.buscar_despesas({"unidade_gestora_id": 1}, 2026, 12, pedido, dormir)
                self.assertEqual(dormir.call_args_list, [mock.call(s) for s in esperas])
                self.assertEqual(pedido.call_count, len(esperas) + 1)

    def test_resposta_lenta_respeita_prazo_total(self):
        import threading
        import time
        liberar = threading.Event()
        try:
            with self.assertRaises(TimeoutError):
                api.consultar_no_prazo(time.monotonic() + 0.05, liberar.wait, 5)
        finally:
            liberar.set()

    def test_prazo_compartilhado_entre_meses(self):
        config = {"prazo": 450, "timeout_s": 180, "unidade_gestora_id": 1}
        pedido = mock.Mock(side_effect=["[]", TimeoutError()])
        with mock.patch.object(api.time, "monotonic", side_effect=[200, 420, 450]):
            api.buscar_despesas(config, 2026, 12, pedido)
            with self.assertRaises(api.PortalIndisponivel):
                api.buscar_despesas(config, 2026, 11, pedido, mock.Mock())
        self.assertEqual([c.args[1] for c in pedido.call_args_list], [180, 30])

    def test_interrompe_sem_gravar_erro_nos_demais(self):
        with mock.patch.object(coleta, "coletar_mes", side_effect=api.PortalIndisponivel):
            _, ok, falhas = coleta.coletar_meses(self.conexao, {}, [(2026, 12), (2026, 11)], "2026-12-20")
        self.assertEqual(ok, 0)
        self.assertEqual(falhas[1], "11/2026 (não tentado)")
        self.assertEqual([r[0] for r in self.conexao.execute("SELECT mes FROM coletas")], [12])

    def test_avisos_na_primeira_leitura_e_logs_publicos(self):
        sigilo = "CREDOR RESERVADO 1234,56"
        mudancas = diff.comparar(12, [], [linha(sigilo, 1234.56)])
        resultado = {"exercicio": 2026, "mes": 12, "avisos": [sigilo], "linhas": [{}]}
        with mock.patch.dict(os.environ, GITHUB_ACTIONS="true"), self.assertLogs("monitor") as logs:
            self.assertEqual(diff.resumo_texto(mudancas), "Mês 12: 1 mudança(s)")
            with mock.patch.object(qdd_coleta.qdd_pdf, "analisar_anexo11", return_value=resultado):
                with self.assertRaises(qdd_coleta.qdd_rede.ErroQdd):
                    qdd_coleta.coletar_qdd(self.conexao, {}, 2026, 12, "2026-12-20", pdf=b"")
            diff.registrar_avisos(coleta.log, "Mês", 12, 2026, [sigilo])
        self.assertNotIn(sigilo, str(logs.output))
        self.assertEqual(len(logs.output), 2)
        with mock.patch.dict(os.environ, GITHUB_ACTIONS="false"):
            self.assertIn(sigilo, diff.resumo_texto(mudancas))
