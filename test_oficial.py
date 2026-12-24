import copy
import unittest

import oficial

A = ("A equipa de resposta a incidentes de segurança informática em Portugal (CERT.PT) registou em 2025 mais 40% de "
     "incidentes do que em 2024, num total de 3.864, segundo o Centro Nacional de Cibersegurança.")
B = ('"Em 2026, até 14 de dezembro, o CERT.PT registou 5.797 incidentes, excluindo a deteção automática, o que '
     'representa um aumento de cerca de 50% face ao total de 2025, com destaque para o ransomware (41%)"')
BASE = {"serie": {"2024": 2758}, "origem": {"2024": "relatorio"}}


class OficialTests(unittest.TestCase):
    def test_extrai_frases_reais(self):
        self.assertEqual(oficial.extrair(A, "2026-04-28"), [(2025, 3864, "", 40)])
        self.assertEqual(oficial.extrair(B, "2026-12-18"), [(2026, 5797, "14/12", 50)])

    def test_ciclo_anual(self):
        j = copy.deepcopy(BASE)
        self.assertTrue(oficial.aceitar(j, 2025, 3864, "", 40, "u", "Lusa", "d"))
        self.assertTrue(oficial.aceitar(j, 2026, 5797, "14/12", 50, "u", "Lusa", "d"))
        self.assertTrue(oficial.aceitar(j, 2026, 6100, "", 58, "u", "Lusa", "d"))   # total final substitui o parcial
        self.assertNotIn("2026", j["parcial"])
        self.assertFalse(oficial.aceitar(j, 2026, 9000, "", None, "u", "Lusa", "d"))
        self.assertTrue(oficial.aceitar(j, 2027, 7000, "", None, "u", "Lusa", "d"))

    def test_recusa_valores_suspeitos(self):
        j = copy.deepcopy(BASE)
        self.assertFalse(oficial.aceitar(j, 2025, 11163, "", None, "u", "x", "d"))
        self.assertFalse(oficial.aceitar(j, 2025, 3864, "", 10, "u", "x", "d"))
        self.assertFalse(oficial.aceitar(j, 2024, 3000, "", None, "u", "x", "d"))
        self.assertEqual(oficial.extrair("O CERT.PT registou 3.000 incidentes em 2026.", "2026-06-01"), [])


if __name__ == "__main__":
    unittest.main()
