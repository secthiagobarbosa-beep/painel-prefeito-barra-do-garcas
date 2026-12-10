"""Testes dos utilitários da publicação na nuvem: relógio, noindex, modo do evento, banco."""
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from tests.comum import RAIZ  # noqa: F401 - garante o sys.path

import modo_do_evento
import testar_acesso
import verificar_db
from monitor_prefeito import painel, relogio


class RelogioTest(unittest.TestCase):
    def test_agora_e_naive_e_em_brasilia(self):
        try:
            from zoneinfo import ZoneInfo
            ZoneInfo(relogio.FUSO)
        except Exception:  # noqa: BLE001
            self.skipTest("tzdata indisponível")
        instante = relogio.agora()
        self.assertIsNone(instante.tzinfo)
        esperado = datetime.now(ZoneInfo(relogio.FUSO)).replace(tzinfo=None)
        self.assertLess(abs((instante - esperado).total_seconds()), 5)

    def test_cai_para_relogio_local_sem_tzdata(self):
        with mock.patch.dict("sys.modules", {"zoneinfo": None}):
            instante = relogio.agora()
        self.assertLess(abs((instante - datetime.now()).total_seconds()), 5)


class NoindexTest(unittest.TestCase):
    TEMPLATE = "<html><head><meta charset=\"utf-8\"></head><body><script>var D=/*__DADOS__*/;</script></body></html>"

    def _montar(self, noindex):
        with tempfile.TemporaryDirectory() as pasta:
            return painel.montar_html(self.TEMPLATE, {"a": 1}, Path(pasta), noindex)

    def test_sem_flag_nao_inclui_meta(self):
        self.assertNotIn("noindex", self._montar(False))

    def test_com_flag_inclui_meta_dentro_do_head(self):
        html = self._montar(True)
        self.assertIn(painel.META_NOINDEX, html)
        self.assertLess(html.index("<head>"), html.index(painel.META_NOINDEX))
        self.assertLess(html.index(painel.META_NOINDEX), html.index("</head>"))

    def test_sem_head_insere_no_inicio(self):
        self.assertTrue(painel._inserir_noindex("<p>x</p>").lstrip().startswith("<meta"))


class ModoDoEventoTest(unittest.TestCase):
    def test_agendamento_completo(self):
        self.assertEqual(modo_do_evento.decidir_modo("schedule", "30 8 * * *"), "completo")

    def test_demais_agendamentos_sao_rapidos(self):
        for cron in ("0,30 9-21 * * *", "0 22 * * *", ""):
            self.assertEqual(modo_do_evento.decidir_modo("schedule", cron), "rapido")

    def test_disparo_manual_usa_entrada(self):
        for modo in modo_do_evento.MODOS:
            self.assertEqual(modo_do_evento.decidir_modo("workflow_dispatch", "", modo), modo)

    def test_disparo_manual_sem_entrada_e_rapido(self):
        self.assertEqual(modo_do_evento.decidir_modo("workflow_dispatch"), "rapido")

    def test_entrada_invalida_e_erro(self):
        with self.assertRaises(ValueError):
            modo_do_evento.decidir_modo("workflow_dispatch", "", "tudo")
        self.assertEqual(modo_do_evento.main(["--evento", "workflow_dispatch", "--entrada", "x"]), 2)


class VerificarDbTest(unittest.TestCase):
    def test_banco_valido_ausente_e_corrompido(self):
        with tempfile.TemporaryDirectory() as pasta:
            bom = Path(pasta) / "bom.db"
            conexao = sqlite3.connect(bom)
            conexao.execute("CREATE TABLE t (x)")
            conexao.commit()
            conexao.close()
            ruim = Path(pasta) / "ruim.db"
            ruim.write_bytes(b"isto nao e sqlite" * 100)
            vazio = Path(pasta) / "vazio.db"
            vazio.write_bytes(b"")
            self.assertTrue(verificar_db.banco_valido(bom))
            self.assertFalse(verificar_db.banco_valido(ruim))
            self.assertFalse(verificar_db.banco_valido(vazio))
            self.assertFalse(verificar_db.banco_valido(Path(pasta) / "nao_existe.db"))


class TestarAcessoTest(unittest.TestCase):
    def test_classificacao_de_status(self):
        for status in (200, 204, 301, 400, 404, 405):
            self.assertTrue(testar_acesso.status_aceitavel(status), status)
        for status in (401, 403, 429, 500, 503):
            self.assertFalse(testar_acesso.status_aceitavel(status), status)


class WorkflowTest(unittest.TestCase):
    def test_crons_e_permissoes(self):
        texto = (RAIZ / ".github" / "workflows" / "coleta.yml").read_text(encoding="utf-8")
        for cron in ('"0,30 9-21 * * *"', '"0 22 * * *"', '"30 8 * * *"'):
            self.assertIn(cron, texto)
        self.assertIn(modo_do_evento.CRON_COMPLETO, texto)
        self.assertIn("cancel-in-progress: false", texto)


if __name__ == "__main__":
    unittest.main()
