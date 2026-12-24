import copy
import unittest

import oficial

REL = "O CNCS publicou o relatório Riscos e Conflitos. "
A = REL + "Em 2025, o CERT.PT registou 3.864 incidentes, mais 40% do que no ano anterior."
BASE = {"serie": {"2024": 2758}, "origem": {"2024": "relatorio"}}


class OficialTests(unittest.TestCase):
    def test_so_com_relatorio_e_ano_fechado(self):
        self.assertEqual(oficial.extrair(A, "2026-10-01"), [(2025, 3864, "", 40)])
        self.assertEqual(oficial.extrair(A.replace(REL, ""), "2026-10-01"), [])
        self.assertEqual(oficial.extrair(REL + "Em 2026, até 14 de dezembro, o CERT.PT registou 5.797 incidentes.", "2026-12-18"), [])

    def test_aceita_um_por_ano_sem_alterar_anteriores(self):
        j = copy.deepcopy(BASE)
        self.assertTrue(oficial.aceitar(j, 2025, 3864, "", 40, "u", "Lusa", "d"))
        self.assertFalse(oficial.aceitar(j, 2025, 3900, "", None, "u", "Lusa", "d"))
        self.assertTrue(oficial.aceitar(j, 2027, 7000, "", None, "u", "Lusa", "d"))   # mesmo que 2026 tenha falhado

    def test_relatorio_substitui_declaracao(self):
        j = {"serie": {"2024": 2758, "2025": 3864, "2026": 5797}, "parcial": {"2026": "14/12"},
             "origem": {"2024": "relatorio", "2025": "declaracao", "2026": "declaracao"}}
        self.assertTrue(oficial.aceitar(j, 2025, 3870, "", None, "u", "x", "d"))
        self.assertTrue(oficial.aceitar(j, 2026, 6100, "", None, "u", "x", "d"))
        self.assertEqual((j["origem"]["2026"], j["parcial"]), ("relatorio", {}))

    def test_recusa_valores_suspeitos(self):
        j = copy.deepcopy(BASE)
        self.assertFalse(oficial.aceitar(j, 2025, 11163, "", None, "u", "x", "d"))
        self.assertFalse(oficial.aceitar(j, 2025, 3864, "", 10, "u", "x", "d"))


if __name__ == "__main__":
    unittest.main()
