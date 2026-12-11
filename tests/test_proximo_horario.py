import unittest
from datetime import datetime

import proximo_horario as ph


class TestProximoHorario(unittest.TestCase):
    def test_meio_do_dia_vai_para_proxima_meia_hora(self):
        self.assertEqual(ph.decidir(datetime(2026, 12, 11, 11, 10)), (20 * 60, "rapido"))

    def test_em_cima_do_horario_pula_para_o_seguinte(self):
        self.assertEqual(ph.decidir(datetime(2026, 12, 11, 11, 0, 0)), (30 * 60, "rapido"))

    def test_madrugada_vai_para_completa_das_0530(self):
        self.assertEqual(ph.decidir(datetime(2026, 12, 11, 4, 0)), (90 * 60, "completo"))

    def test_depois_da_completa_vem_rapida_das_06(self):
        self.assertEqual(ph.decidir(datetime(2026, 12, 11, 5, 35)), (25 * 60, "rapido"))

    def test_ultima_rapida_e_19h(self):
        self.assertEqual(ph.decidir(datetime(2026, 12, 11, 18, 45)), (15 * 60, "rapido"))

    def test_noite_longa_vira_relogio(self):
        self.assertEqual(ph.decidir(datetime(2026, 12, 11, 19, 5)), (ph.ESPERA_MAXIMA_S, "relogio"))

    def test_fim_da_noite_vai_para_completa_do_dia_seguinte(self):
        espera, modo = ph.decidir(datetime(2026, 12, 11, 23, 30))
        self.assertEqual((espera, modo), (6 * 3600, "completo") if 6 * 3600 <= ph.ESPERA_MAXIMA_S
                         else (ph.ESPERA_MAXIMA_S, "relogio"))

    def test_virada_de_ano(self):
        self.assertEqual(ph.proxima(datetime(2026, 12, 31, 23, 0))[0], datetime(2027, 1, 1, 5, 30))


if __name__ == "__main__":
    unittest.main()
