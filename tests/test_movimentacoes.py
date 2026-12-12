import unittest

from tests.comum import linha

from monitor_prefeito import movimentacoes as mov

SAUDE = "07 - SECRETARIA MUNICIPAL DE SAÚDE"
URBANO = "13 - SECRETARIA MUNICIPAL DE DESENVOLVIMENTO URBANO E SUSTENTÁVEL"
QUANDO = "2026-12-10T13:03:00"


def derivar(antes, depois):
    return mov.movimentacoes_do_par(12, antes, depois, QUANDO)


class TestDerivacao(unittest.TestCase):
    def test_pagamento_empenho_e_liquidacao(self):
        antes = [linha("ENERGISA", 100, 100, 50, orgao=SAUDE)]
        depois = [linha("ENERGISA", 150, 120, 80, orgao=SAUDE)]
        resultado = {m["tipo"]: m for m in derivar(antes, depois)}
        self.assertEqual(set(resultado), {"empenho", "liquidacao", "pagamento"})
        self.assertEqual(resultado["empenho"]["valor"], 50.0)
        self.assertEqual(resultado["liquidacao"]["valor"], 20.0)
        self.assertEqual(resultado["pagamento"]["valor"], 30.0)
        m = resultado["pagamento"]
        self.assertEqual((m["secretaria_codigo"], m["secretaria"], m["credor"], m["mes"],
                          m["quando"]), ("07", "Saúde", "ENERGISA", 12, QUANDO))

    def test_reducoes_nao_misturam_estagios(self):
        antes = [linha("A", 90, 80, 70)]
        depois = [linha("A", 85, 60, 80)]
        self.assertEqual([(m["tipo"], m["estagio"], m["valor"]) for m in derivar(antes, depois)],
                         [("anulacao", "empenho", 5), ("anulacao", "liquidacao", 20),
                          ("pagamento", "pagamento", 10)])

    def test_anulacao_tem_valor_positivo(self):
        antes = [linha("A", 100, 0, 0, orgao=SAUDE)]
        depois = [linha("A", 70, 0, 0, orgao=SAUDE)]
        resultado = derivar(antes, depois)
        self.assertEqual([(m["tipo"], m["valor"]) for m in resultado], [("anulacao", 30.0)])

    def test_credor_novo_conta_tudo_e_removido_vira_anulacao(self):
        novo = derivar([], [linha("NOVO", 10, 0, 0, orgao=URBANO)])
        self.assertEqual([(m["tipo"], m["valor"]) for m in novo], [("empenho", 10.0)])
        removido = derivar([linha("X", 10, 0, 0, orgao=URBANO)], [])
        self.assertEqual([(m["tipo"], m["valor"]) for m in removido], [("anulacao", 10.0)])

    def test_sem_mudanca_nao_gera_nada(self):
        base = [linha("A", 10, 5, 1, orgao=SAUDE)]
        self.assertEqual(derivar(base, list(base)), [])

    def test_mesmo_credor_em_orgaos_distintos_fica_separado(self):
        antes = [linha("A", 0, 0, 0, orgao=SAUDE), linha("A", 0, 0, 0, orgao=URBANO)]
        depois = [linha("A", 5, 0, 0, orgao=SAUDE), linha("A", 7, 0, 0, orgao=URBANO)]
        resultado = {m["secretaria_codigo"]: m["valor"] for m in derivar(antes, depois)}
        self.assertEqual(resultado, {"07": 5.0, "13": 7.0})

    def test_soma_por_tipo_ignora_anulacao(self):
        movs = [{"tipo": "empenho", "valor": 10.0}, {"tipo": "pagamento", "valor": 4.0},
                {"tipo": "anulacao", "valor": 3.0}]
        self.assertEqual(mov.somar_por_tipo(movs),
                         {"empenhado": 10.0, "liquidado": 0.0, "pago": 4.0})


if __name__ == "__main__":
    unittest.main()
