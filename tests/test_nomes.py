import unittest

from monitor_prefeito.nomes import limpar_nome, nome_curto


class TestNomeCurto(unittest.TestCase):
    def test_exemplos_do_contrato(self):
        casos = {
            "SECRETARIA MUNICIPAL DE EDUCAÇÃO, ESPORTE E LAZER": "Educação, Esporte e Lazer",
            "SECRETARIA MUNICIPAL DE SAÚDE": "Saúde",
            "PROCURADORIA GERAL DO MUNICIPIO": "Procuradoria Geral do Município",
            "SECRETARIA MUNICIPAL DE DESENVOLVIMENTO URBANO E SUSTENTÁVEL":
                "Desenvolvimento Urbano e Sustentável",
            "SECRETARIA MUNICIPAL DE INCLUSÃO E  ASSISTÊNCIA SOCIAL": "Inclusão e Assistência Social",
            "FUNDO MUNICIPAL DE SAÚDE": "Fundo Municipal de Saúde",
            "PODER EXECUTIVO MUNICIPAL": "Poder Executivo Municipal",
        }
        for entrada, esperado in casos.items():
            self.assertEqual(nome_curto(entrada), esperado, entrada)

    def test_restaura_acentos_ausentes(self):
        self.assertEqual(nome_curto("SECRETARIA MUNICIPAL DE SAUDE"), "Saúde")
        self.assertEqual(nome_curto("SECRETARIA MUNICIPAL DE COMUNICACAO SOCIAL"),
                         "Comunicação Social")

    def test_aceita_prefixo_de_codigo_e_caractere_de_substituicao(self):
        self.assertEqual(nome_curto("07 - SECRETARIA MUNICIPAL DE SA�DE"), "Sade")
        self.assertEqual(limpar_nome("07 - CONTROLADORIA  GERAL"), "CONTROLADORIA GERAL")

    def test_artigos_feminino_e_plural(self):
        self.assertEqual(nome_curto("SECRETARIA MUNICIPAL DA MULHER"), "Mulher")
        self.assertEqual(nome_curto("SECRETARIA MUNICIPAL DOS TRANSPORTES"), "Transportes")


if __name__ == "__main__":
    unittest.main()
