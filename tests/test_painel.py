"""gerar_painel: troca do marcador, escape de '<', inlining de CSS/JS e escrita atômica."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from monitor_prefeito import painel, storage

MODELO = """<!DOCTYPE html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="painel.css">
<link rel="stylesheet" href="https://exemplo.com/externo.css">
<link href="outro.css" rel="stylesheet" />
</head><body>
<script id="dados" type="application/json">/*__DADOS__*/</script>
<script src="painel.js"></script>
<script src="https://exemplo.com/cdn.js"></script>
</body></html>"""


class TestGerarPainel(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp())
        (self.pasta / "painel").mkdir()
        (self.pasta / "painel" / "template.html").write_text(MODELO, encoding="utf-8")
        (self.pasta / "painel" / "painel.css").write_text("body{color:red}", encoding="utf-8")
        (self.pasta / "painel" / "outro.css").write_text("h1{margin:0}", encoding="utf-8")
        (self.pasta / "painel" / "painel.js").write_text(
            "var a='</script>'; // /*__DADOS__*/", encoding="utf-8")
        self.conexao = storage.abrir(self.pasta / "dados" / "monitor.db")

    def tearDown(self):
        self.conexao.close()
        shutil.rmtree(self.pasta, ignore_errors=True)

    def test_serializar_escapa_menor_que(self):
        texto = painel.serializar_dados({"x": "</script><b>"})
        self.assertNotIn("<", texto)
        self.assertEqual(json.loads(texto)["x"], "</script><b>")

    def test_gera_arquivo_unico_autocontido(self):
        destino = painel.gerar_painel(self.conexao, 2026, self.pasta)
        self.assertEqual(destino.name, "Painel do Prefeito.html")
        html = destino.read_text(encoding="utf-8")
        self.assertNotIn("/*__DADOS__*/</script>", html)
        self.assertIn("<style>\nbody{color:red}", html)
        self.assertIn("h1{margin:0}", html)
        self.assertNotIn('href="painel.css"', html)
        self.assertIn("var a='<\\/script>';", html)  # </script> dentro do JS foi neutralizado
        self.assertIn('href="https://exemplo.com/externo.css"', html)  # externos ficam
        self.assertIn('src="https://exemplo.com/cdn.js"', html)
        bloco = html.split('type="application/json">')[1].split("</script>")[0]
        self.assertEqual(json.loads(bloco)["versao"], 1)
        self.assertFalse((self.pasta / "Painel do Prefeito.html.tmp").exists())

    def test_marcador_dentro_do_js_inlinado_nao_e_substituido(self):
        html = painel.gerar_painel(self.conexao, 2026, self.pasta).read_text(encoding="utf-8")
        self.assertIn("// /*__DADOS__*/", html)

    def test_grava_json_de_depuracao(self):
        painel.gerar_painel(self.conexao, 2026, self.pasta)
        dados = json.loads((self.pasta / "dados" / "dados_painel.json").read_text(encoding="utf-8"))
        self.assertEqual(dados["exercicio"], 2026)

    def test_modelo_ausente_da_erro_claro(self):
        (self.pasta / "painel" / "template.html").unlink()
        with self.assertRaises(painel.ErroPainel) as contexto:
            painel.gerar_painel(self.conexao, 2026, self.pasta)
        self.assertIn("template.html", str(contexto.exception))

    def test_modelo_sem_marcador_da_erro(self):
        with self.assertRaises(painel.ErroPainel):
            painel.montar_html("<html></html>", {}, self.pasta)

    def test_nao_inlina_arquivo_fora_da_pasta_painel(self):
        (self.pasta / "segredo.js").write_text("SEGREDO", encoding="utf-8")
        html = painel.montar_html(
            '<script src="../segredo.js"></script>/*__DADOS__*/', {}, self.pasta / "painel")
        self.assertNotIn("SEGREDO", html)

    def test_substitui_arquivo_existente_atomicamente(self):
        destino = self.pasta / "Painel do Prefeito.html"
        destino.write_text("antigo", encoding="utf-8")
        painel.gerar_painel(self.conexao, 2026, self.pasta)
        self.assertNotEqual(destino.read_text(encoding="utf-8"), "antigo")


class TestEscritaAtomica(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.pasta, ignore_errors=True)

    def test_repete_em_permissao_negada_e_arquivo_nao_encontrado(self):
        destino = self.pasta / "p.html"
        real = painel.os.replace
        falhas = [PermissionError("preso"), FileNotFoundError("sumiu")]

        def instavel(origem, alvo):
            if falhas:
                raise falhas.pop(0)
            return real(origem, alvo)
        with mock.patch.object(painel.os, "replace", instavel), \
                mock.patch.object(painel.time, "sleep"):
            painel.escrever_atomico(destino, "ok")
        self.assertEqual(destino.read_text(encoding="utf-8"), "ok")
        self.assertEqual([p.name for p in self.pasta.iterdir()], ["p.html"])  # sem .tmp sobrando

    def test_desiste_depois_das_tentativas_e_limpa_temporarios(self):
        destino = self.pasta / "p.html"
        with mock.patch.object(painel.os, "replace", side_effect=PermissionError("preso")), \
                mock.patch.object(painel.time, "sleep"):
            with self.assertRaises(PermissionError):
                painel.escrever_atomico(destino, "ok", tentativas=3)
        self.assertEqual(list(self.pasta.iterdir()), [])


class TestRedeQdd(unittest.TestCase):
    def test_http_exception_vira_erro_qdd(self):
        import http.client
        from monitor_prefeito import qdd_rede

        class Abridor:
            def open(self, pedido, timeout=None):
                raise http.client.RemoteDisconnected("caiu")
        pedido = qdd_rede.urllib.request.Request("https://exemplo.test/x")
        with mock.patch.object(qdd_rede.time, "sleep"):
            with self.assertRaises(qdd_rede.ErroQdd):
                qdd_rede._requisitar(Abridor(), pedido, 1, 2, 0)


if __name__ == "__main__":
    unittest.main()
