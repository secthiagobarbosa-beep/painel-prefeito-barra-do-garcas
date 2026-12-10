"""Parser sobre a resposta SEM filtro de órgão (todos os órgãos) de dezembro/2026."""
import unittest
from collections import defaultdict

from tests.comum import carregar_fixture, linha

from monitor_prefeito import parser


class TestTodosOsOrgaos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dados = carregar_fixture("todos_orgaos_2026_12.json")
        cls.resultado = parser.interpretar(cls.dados)

    def test_sem_avisos(self):
        self.assertEqual(self.resultado.avisos, ())

    def test_22_orgaos_sob_varias_funcoes(self):
        self.assertEqual(len(self.resultado.orgaos), 22)
        codigos = {o.orgao.split(" - ")[0] for o in self.resultado.orgaos}
        self.assertEqual(len(codigos), 15)  # o mesmo órgão aparece sob mais de uma função

    def test_soma_por_orgao_igual_a_raiz_despesas(self):
        raiz = self.dados[0]
        for campo, indice in (("vlr_empenhado", "empenhado"), ("vlr_liquidado", "liquidado"),
                              ("vlr_pago", "pago")):
            soma = sum(getattr(l, indice) for l in self.resultado.linhas)
            self.assertAlmostEqual(soma, raiz[campo], places=2, msg=campo)

    def test_soma_por_codigo_de_orgao_bate_com_nos_de_orgao(self):
        por_codigo = defaultdict(float)
        for l in self.resultado.linhas:
            por_codigo[l.orgao_codigo] += l.empenhado
        esperado = defaultdict(float)
        for o in self.resultado.orgaos:
            esperado[o.orgao.split(" - ")[0]] += o.empenhado
        for codigo, valor in esperado.items():
            self.assertAlmostEqual(por_codigo[codigo], valor, places=2, msg=codigo)

    def test_prefixo_do_credor_nao_vaza_para_o_nome(self):
        for l in self.resultado.linhas:
            self.assertFalse(l.credor[:5].strip().isdigit() and l.credor[2:5] == " - ", l.credor)


class TestConsolidar(unittest.TestCase):
    def test_soma_chaves_repetidas(self):
        linhas = [linha("A", 10, 5, 1), linha("A", 2, 2, 2), linha("B", 1, 1, 1)]
        consolidadas = parser.consolidar_linhas(linhas)
        self.assertEqual(len(consolidadas), 2)
        self.assertEqual((consolidadas[0].empenhado, consolidadas[0].liquidado,
                          consolidadas[0].pago), (12, 7, 3))

    def test_mesmo_credor_em_orgaos_diferentes_nao_funde(self):
        a = linha("A", 1, orgao="07 - SAÚDE")
        b = linha("A", 1, orgao="13 - URBANO")
        self.assertEqual(len(parser.consolidar_linhas([a, b])), 2)


if __name__ == "__main__":
    unittest.main()
