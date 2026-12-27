import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import collect


def item(title):
    return {"date": "2026-01-02", "title": title, "source": "RTP", "url": "https://example.test/"}


class QuarantineTests(unittest.TestCase):
    def test_merge_preserves_persisted_and_legacy_deduplicates_and_respects_curation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "site" / "data.json"
            out.parent.mkdir()
            out.write_text(json.dumps({"events": [], "quarentena": [item("Persistido"), item("Duplicado"), item("Aprovado")]}))
            legacy = root / "quarentena.json"
            legacy.write_text(json.dumps({"itens": [item("Legado"), item("DUPLICADO"), item("Excluido")]}))
            with patch.object(collect, "OUT", out), patch.object(collect, "QUARENTENA", legacy), \
                 patch.object(collect, "_quar_new", [item("Novo")]), \
                 patch.object(collect, "APROV", {("2026-01-02", collect._norm("Aprovado"))}), \
                 patch.object(collect, "EXCL", {("2026-01-02", collect._norm("Excluido"))}), \
                 patch.object(collect, "_health", {}):
                collect.merge_save([])
            persisted = json.loads(out.read_text())["quarentena"]
            saved = json.loads(legacy.read_text())["itens"]
            self.assertEqual(persisted, saved)
            self.assertEqual({i["title"] for i in saved}, {"Persistido", "Duplicado", "Legado", "Novo"})


class PortugalSignalTests(unittest.TestCase):
    def test_portuguese_companies_count_as_signal(self):
        for t in ("Ciberataque a plataforma do Credibom expõe clientes",
                  "Fidelidade confirma ameaça de ciberataque",
                  "Ciberataque à Fidelidade em investigação"):
            self.assertTrue(collect.has_pt(t), t)

    def test_loyalty_is_not_the_insurer(self):
        for t in ("Phishing usa programa de fidelidade para roubar dados",
                  "Fidelidade de clientes em risco após fuga de dados",
                  "Cartões de Fidelidade alvo de malware"):
            self.assertFalse(collect.has_pt(t), t)


class EntityTests(unittest.TestCase):
    def test_html_entities_are_decoded(self):
        self.assertEqual(collect.clean_title("Ataque &quot;grave&quot; na EDP", "RTP"), 'Ataque "grave" na EDP')
        self.assertEqual(collect._norm(collect.clean_title("A &#39;B&#39;", "RTP")), "ab")


class TipoManualTests(unittest.TestCase):
    def test_curadoria_fixes_the_type(self):
        t = "Ciberataque à EDP"
        ev = [{"date": "2026-01-02", "kind": "noticia", "title": t, "source": "RTP", "url": "https://x.pt/a"}]
        with patch.object(collect, "_load_tipos", return_value={("2026-01-02", collect._norm(t)): "contexto"}):
            collect.assign_groups(ev)
        self.assertEqual(ev[0]["tp"], "contexto")
        self.assertEqual(ev[0]["ent"], "")


class RansomwareSemNomeTests(unittest.TestCase):
    def test_victim_never_reaches_the_event(self):
        v = {"attackdate": "2026-01-02", "group": "qilin", "activity": "Technology",
             "description": "acme.pt Acme Lda (NIF 500000000), +351 210000000",
             "victim": "Acme Lda", "id": "YWNtZUBxaWxpbg=="}
        with patch.object(collect, "_rw_fetch", return_value=[v, dict(v, activity="acme.pt", id="eA==")]):
            a, b = collect.from_ransomware()
        for ev in (a, b):
            self.assertNotRegex(ev["title"] + ev["rid"], r"(?i)acme|NIF|351|YWNtZUBxaWxpbg")
        self.assertIn("setor: Tecnologia", a["title"])
        self.assertIn("setor n/d", b["title"])
        self.assertNotEqual(a["rid"], b["rid"])


class NewsTests(unittest.TestCase):
    def test_invalid_date_skips_only_that_item(self):
        rss = b'''<rss><channel>
          <item><title>Ciberataque em Portugal</title><link>https://example.test/one</link><source>RTP</source><pubDate>bad date</pubDate></item>
          <item><title>Ransomware em Portugal</title><link>https://example.test/two</link><source>RTP</source><pubDate>Mon, 02 Jan 2023 10:00:00 GMT</pubDate></item>
        </channel></rss>'''
        with patch.object(collect, "get", return_value=rss), patch.object(collect, "EXCL", set()), patch.object(collect, "APROV", set()):
            events = collect.news_events("teste")
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["url"], "https://example.test/two")
        self.assertEqual(events[0]["date"], "2023-01-02")


if __name__ == "__main__":
    unittest.main()
