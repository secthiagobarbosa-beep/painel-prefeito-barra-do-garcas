"""QDD multi-órgão: leitura do PDF (reais), agregação por órgão, replay do formulário,
persistência e coleta isolada."""
import html
import io
import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from tests.comum import FIXTURES

from monitor_prefeito import qdd_coleta, qdd_db, qdd_pdf, qdd_rede, storage

PDF_TODOS = FIXTURES / "anexo11_todos_orgaos_2026_12.pdf"
PDF_ORGAO_13 = FIXTURES / "anexo11_orgao13_2026_11.pdf"
CHAVE, IV = "FFFFFF3C4B387AFF2216FFFFFFFF19FF", "8722E2EA52FD44F599D35D1534485D8E"
EVENTO_CIFRADO = "8722e2ea52fd44f599d35d1534485d8ef8296afa18cd5b02603cc42eb617585b"


def dotacao(orgao, acao, autorizado, realizado, nome="ORGAO", unidade="001"):
    colunas = {c: 0.0 for c in qdd_pdf.COLUNAS_VALOR}
    colunas.update(autorizado_total=autorizado, realizado_total=realizado,
                   saldo=round(autorizado - realizado, 2))
    return {"orgao_codigo": orgao, "orgao_nome": nome, "unidade_codigo": unidade,
            "unidade_nome": "U", "funcao": "15", "subfuncao": "122", "programa": "0116",
            "acao": acao, "elemento": "3390390000", "fonte": "15000000000",
            "codigo_completo": f"15.122.0116.{acao}-3390390000-15000000000", "titulo": "T",
            **colunas}


class TestAgregacao(unittest.TestCase):
    def test_soma_por_orgao_e_por_acao(self):
        linhas = [dotacao("07", "2451", 600, 500), dotacao("07", "2451", 400, 300, unidade="002"),
                  dotacao("07", "2452", 100, 10), dotacao("13", "1254", 50, 25)]
        agregado = qdd_pdf.agregar_por_orgao(linhas)
        self.assertEqual(set(agregado), {"07", "13"})
        saude = agregado["07"]
        self.assertEqual((saude["autorizado"], saude["realizado"], saude["saldo"]),
                         (1100.0, 810.0, 290.0))
        self.assertEqual(saude["acoes"]["2451"],
                         {"autorizado": 1000.0, "realizado": 800.0, "saldo": 200.0})
        self.assertEqual(agregado["13"]["acoes"]["1254"]["saldo"], 25.0)

    def test_lista_vazia(self):
        self.assertEqual(qdd_pdf.agregar_por_orgao([]), {})


class TestPdfTodosOsOrgaos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resultado = qdd_pdf.analisar_anexo11(PDF_TODOS.read_bytes())
        cls.agregado = qdd_pdf.agregar_por_orgao(cls.resultado["linhas"])

    def test_periodo_e_sem_avisos(self):
        self.assertEqual((self.resultado["mes"], self.resultado["exercicio"]),
                         (12, 2026))
        self.assertEqual(self.resultado["avisos"], [])

    def test_quinze_orgaos(self):
        self.assertEqual(sorted(self.agregado), [f"{n:02d}" for n in range(2, 17)])
        self.assertEqual(sorted(self.resultado["totais_orgao"]), sorted(self.agregado))

    def test_soma_das_dotacoes_fecha_com_total_do_orgao(self):
        for codigo, totais in self.resultado["totais_orgao"].items():
            org = self.agregado[codigo]
            self.assertAlmostEqual(org["autorizado"], totais[2], places=2, msg=codigo)
            self.assertAlmostEqual(org["realizado"], totais[6], places=2, msg=codigo)
            self.assertAlmostEqual(org["saldo"], totais[7], places=2, msg=codigo)

    def test_valores_conhecidos_da_smdus(self):
        smdus = self.agregado["13"]
        self.assertEqual(smdus["autorizado"], 36864518.25)
        self.assertEqual(smdus["realizado"], 32491963.05)
        self.assertEqual(smdus["saldo"], 4372555.20)

    def test_mesma_unidade_em_orgaos_diferentes_nao_mistura(self):
        pares = {(l["orgao_codigo"], l["unidade_codigo"]) for l in self.resultado["linhas"]}
        self.assertIn(("07", "001"), pares)
        self.assertIn(("13", "001"), pares)
        self.assertTrue(all(l["orgao_codigo"] for l in self.resultado["linhas"]))


class TestPdfUmOrgao(unittest.TestCase):
    def test_pdf_de_um_so_orgao_continua_valido(self):
        resultado = qdd_pdf.analisar_anexo11(PDF_ORGAO_13.read_bytes())
        self.assertEqual(resultado["avisos"], [])
        self.assertEqual({l["orgao_codigo"] for l in resultado["linhas"]}, {"13"})
        self.assertEqual(len(resultado["linhas"]), 61)
        self.assertEqual((resultado["mes"], resultado["exercicio"]), (11, 2026))

    def test_pdf_invalido(self):
        with self.assertRaises(qdd_rede.ErroQdd):
            qdd_pdf.analisar_anexo11(b"isto nao e um pdf")


def _pagina_formulario():
    estado = {"GX_AJAX_KEY": CHAVE, "GX_AJAX_IV": IV,
              "GX_AUTH_RBALANCETE_MENSAL_TCE_PORTAL_TRANSPARENCIA": "jwt-x",
              "vSDT_SESSAO": {"exercicio_id": 26, "exercicio": 2026, "unidade_gestora_id": 1,
                              "unidade_gestora_descricao": "PREFEITURA"},
              **{f"gxhash_{n}": f"hash-{n}" for n in qdd_rede._HASHES_PARMS}}
    texto = html.escape(json.dumps(estado), quote=True)
    return (f"<html><form><input type=\"hidden\" name=\"GXState\" value='{texto}'/></form>"
            "</html>").encode("utf-8")


class RespostaFalsa(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class AbridorFalso:
    def __init__(self, pdf: bytes):
        self.pedidos, self.pdf = [], pdf

    def open(self, pedido, timeout=None):
        self.pedidos.append(pedido)
        if len(self.pedidos) == 1:
            return RespostaFalsa(_pagina_formulario())
        if len(self.pedidos) == 2:
            corpo = {"gxProps": [{"INNEWWINDOW1": {"Target": "arcomparativo?ABC"}}]}
            return RespostaFalsa(json.dumps(corpo).encode("utf-8"))
        return RespostaFalsa(self.pdf)


class TestReplay(unittest.TestCase):
    def test_cifra_do_evento_igual_a_do_javascript(self):
        self.assertEqual(qdd_rede.cifrar_gx("gxfullajaxEvt", CHAVE, IV), EVENTO_CIFRADO)

    def test_aes_vetor_oficial_fips197(self):
        chaves = qdd_rede._expandir_chave(bytes.fromhex("000102030405060708090a0b0c0d0e0f"))
        cifrado = qdd_rede._cifrar_bloco(bytes.fromhex("00112233445566778899aabbccddeeff"), chaves)
        self.assertEqual(cifrado.hex(), "69c4e0d86a7b0430d8cdb78070b4c55a")

    def test_parms_levam_intervalo_de_orgaos_final_antes_do_inicial(self):
        estado = qdd_rede.extrair_estado_gx(_pagina_formulario().decode("utf-8"))
        parms = qdd_rede.montar_parms(estado, 2026, 12, "01", "99")
        self.assertEqual(len(parms), 86)
        self.assertEqual((parms[0], parms[5]), (2026, 12))
        self.assertEqual((parms[59], parms[60]), ("99", "01"))  # vORGAO_FINAL_1, vORGAO_INICIAL_1
        self.assertEqual(parms[65], qdd_rede.RELATORIO_ANEXO_11)

    def test_fluxo_completo_com_http_simulado(self):
        pdf = PDF_TODOS.read_bytes()
        abridor = AbridorFalso(pdf)
        obtido = qdd_rede.baixar_anexo11(2026, 12, "01", "99", abridor=abridor, pausa=0,
                                         agora_ms=42)
        self.assertEqual(obtido, pdf)
        corpo = json.loads(abridor.pedidos[1].data.decode("utf-8"))
        self.assertEqual((corpo["parms"][59], corpo["parms"][60]), ("99", "01"))

    def test_resposta_que_nao_e_pdf_e_mes_invalido(self):
        with self.assertRaises(qdd_rede.ErroQdd):
            qdd_rede.baixar_anexo11(2026, 12, abridor=AbridorFalso(b"<html>"), pausa=0)
        with self.assertRaises(qdd_rede.ErroQdd):
            qdd_rede.baixar_anexo11(2026, 13, abridor=AbridorFalso(b""), pausa=0)


class BaseBanco(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.conexao = storage.abrir(Path(self.pasta.name) / "m.db")
        self.config = {"pausa_entre_chamadas_s": 0}
        self.hoje = datetime(2026, 12, 10, 13, 0)

    def tearDown(self):
        self.conexao.close()
        self.pasta.cleanup()


class TestPersistenciaECooleta(BaseBanco):
    def baixar_fixture(self, *args, **kwargs):
        self.chamadas = getattr(self, "chamadas", []) + [args]
        return PDF_TODOS.read_bytes()

    def test_coleta_grava_e_repete_como_confirmacao(self):
        self.assertFalse(qdd_coleta.coletar_qdd_seguro(
            self.conexao, self.config, 2026, self.hoje, self.baixar_fixture))
        self.assertEqual(self.chamadas, [(2026, 12, "01", "99")])
        self.assertFalse(qdd_coleta.coletar_qdd_seguro(
            self.conexao, self.config, 2026, self.hoje, self.baixar_fixture))
        status = [r[0] for r in self.conexao.execute("SELECT status FROM qdd_coletas ORDER BY id")]
        self.assertEqual(status, ["ok", "confirmado"])
        atual = qdd_db.ultimo_snapshot_geral(self.conexao)
        self.assertEqual(len({l["orgao_codigo"] for l in
                              qdd_db.linhas_da_coleta(self.conexao, atual["id"])}), 15)

    def test_falha_de_rede_e_isolada_e_registrada(self):
        def quebrado(*args, **kwargs):
            raise qdd_rede.ErroQdd("portal fora do ar")
        self.assertTrue(qdd_coleta.coletar_qdd_seguro(
            self.conexao, self.config, 2026, self.hoje, quebrado))
        linha = self.conexao.execute("SELECT status, mensagem FROM qdd_coletas").fetchone()
        self.assertEqual(linha["status"], "erro")

    def test_excecao_inesperada_nao_propaga(self):
        def estranho(*args, **kwargs):
            raise RuntimeError("bug")
        self.assertTrue(qdd_coleta.coletar_qdd_seguro(
            self.conexao, self.config, 2026, self.hoje, estranho))

    def test_periodo_do_pdf_diferente_do_pedido_e_rejeitado(self):
        hoje = datetime(2026, 11, 10)
        self.assertTrue(qdd_coleta.coletar_qdd_seguro(
            self.conexao, self.config, 2026, hoje, self.baixar_fixture))  # PDF é de dezembro
        self.assertIsNone(qdd_db.ultimo_snapshot_geral(self.conexao))

    def test_resposta_parcial_e_rejeitada_e_mantem_o_anterior(self):
        qdd_coleta.coletar_qdd(self.conexao, self.config, 2026, 12, "2026-12-10 08:00:00",
                               pdf=PDF_TODOS.read_bytes())
        # PDF de um órgão só, mas rotulado como dezembro: simula resposta parcial
        parcial = qdd_pdf.analisar_anexo11(PDF_TODOS.read_bytes())
        parcial["linhas"] = [l for l in parcial["linhas"] if l["orgao_codigo"] == "13"]
        with self.assertRaises(qdd_rede.ErroQdd):
            qdd_coleta._validar(self.conexao, parcial, 2026, 12)

    def test_precisa_coletar_depende_da_idade(self):
        self.assertTrue(qdd_coleta.precisa_coletar(self.conexao, self.hoje, 3))
        qdd_coleta.coletar_qdd(self.conexao, self.config, 2026, 12,
                               self.hoje.strftime("%Y-%m-%d %H:%M:%S"), pdf=PDF_TODOS.read_bytes())
        self.assertFalse(qdd_coleta.precisa_coletar(self.conexao, self.hoje + timedelta(hours=1), 3))
        self.assertTrue(qdd_coleta.precisa_coletar(self.conexao, self.hoje + timedelta(hours=3), 3))

    def test_erro_conta_como_tentativa_e_so_repete_apos_3h(self):
        qdd_db.registrar_erro(self.conexao, self.hoje.strftime("%Y-%m-%d %H:%M:%S"), 2026, 12,
                              "resposta parcial")
        self.assertFalse(qdd_coleta.precisa_coletar(self.conexao, self.hoje + timedelta(hours=1), 3))
        self.assertTrue(qdd_coleta.precisa_coletar(self.conexao, self.hoje + timedelta(hours=3), 3))

    def test_tentativa_filtra_por_exercicio(self):
        qdd_db.registrar_erro(self.conexao, "2026-12-10 13:00:00", 2026, 12, "x")
        self.assertTrue(qdd_coleta.precisa_coletar(self.conexao, self.hoje, 24, 2025))
        self.assertFalse(qdd_coleta.precisa_coletar(self.conexao, self.hoje, 24, 2026))

    def test_periodo_qdd(self):
        self.assertEqual(qdd_coleta.periodo_qdd(2026, datetime(2026, 5, 3)), 5)
        self.assertEqual(qdd_coleta.periodo_qdd(2025, datetime(2026, 5, 3)), 12)


if __name__ == "__main__":
    unittest.main()
