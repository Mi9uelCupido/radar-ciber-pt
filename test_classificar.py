import unittest

import classificar
import collect


def ev(dia, titulo):
    return {"date": dia, "kind": "noticia", "title": titulo, "source": "RTP", "url": "https://example.test/" + titulo[:9]}


class TipoTests(unittest.TestCase):
    def test_tipos(self):
        for titulo, esperado in [
            ("Município de Barcelos vítima de ataque informático", "incidente"),
            ("CGD repõe serviços digitais após ciberataque", "incidente"),
            ("Detetada tentativa de ataque informático ao sistema do Hospital de Ponta Delgada", "incidente"),
            ("Alegada fuga de dados de 11 milhões de registos em Portugal está à venda na internet", "incidente"),
            ("Autoridade Tributária alerta para novo email de phishing", "alerta"),
            ("Houve um ciberataque por dia a bancos em Portugal em Dezembro", "contexto"),
            ("SIS alerta contra ciberataque das secretas russas", "contexto"),
            ("Phishing: PJ detém quatro mulheres", "contexto"),
            ("BCP afasta possibilidade de ciberataque após restrições de serviços", "contexto"),
            ("Ministério da Educação desmente ataque informático", "contexto"),
        ]:
            with self.subTest(titulo):
                self.assertEqual(classificar.tipo(titulo), esperado)

    def test_empresa_fora_da_lista(self):
        self.assertEqual(classificar.entidade("Padaria Zulmira alvo de ciberataque"), "Padaria Zulmira")
        self.assertEqual(classificar.entidade("Ciberataque à Farfetch expõe dados"), "Farfetch")
        self.assertEqual(classificar.entidade("Portugal alvo de ciberataques"), "")


class GruposTests(unittest.TestCase):
    def grupos(self, *evs):
        collect.assign_groups(list(evs))
        return [e["g"] for e in evs]

    def test_mesma_entidade_fica_junta_apesar_da_pausa(self):
        a, b = self.grupos(ev("2022-08-26", "TAP alvo de ciberataque"), ev("2022-09-13", "PJ acompanha ciberataque à TAP"))
        self.assertEqual(a, b)

    def test_entidades_diferentes_no_mesmo_dia_nao_se_misturam(self):
        a, b = self.grupos(ev("2022-02-10", "PJ investiga ataque informático à Vodafone"),
                           ev("2022-02-10", "PJ investiga ataque informático aos laboratórios Germano de Sousa"))
        self.assertNotEqual(a, b)

    def test_segundo_ataque_e_outro_caso(self):
        a, b = self.grupos(ev("2022-05-14", "Agência Lusa alvo de ataque informático"),
                           ev("2022-05-25", "Agência Lusa alvo do segundo ataque informático em duas semanas"))
        self.assertNotEqual(a, b)

    def test_caso_antigo_nao_absorve_um_novo(self):
        a, b = self.grupos(ev("2025-03-25", "Worten alvo de ataque informático"), ev("2026-11-12", "Worten alvo de ciberataque"))
        self.assertNotEqual(a, b)


if __name__ == "__main__":
    unittest.main()
