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


class MarcaMultinacionalTests(unittest.TestCase):
    def test_brand_abroad_is_not_a_portugal_signal(self):
        for t in ("Vodafone do Reino Unido confirma ciberataque", "Vodafone alvo de ataque informático no Reino Unido"):
            self.assertFalse(collect.has_pt(t), t)
        self.assertTrue(collect.has_pt("Vodafone Portugal alvo de ciberataque como no Reino Unido"))
        self.assertTrue(collect.has_pt("Vodafone alvo de ciberataque"))


class RecolhaParalelaTests(unittest.TestCase):
    def test_a_failing_source_does_not_stop_the_others_and_order_is_kept(self):
        def fake(url, timeout=30):
            if "b" in url:
                raise OSError("x")
            return url.encode()
        with patch.object(collect, "get", fake):
            self.assertEqual(collect.fetch_all([("A", "a"), ("B", "b"), ("C", "c")]),
                             [("A", b"a"), ("B", None), ("C", b"c")])


class HistoricoTests(unittest.TestCase):
    def run_merge(self, root, content):
        out = root / "site" / "data.json"
        out.parent.mkdir()
        out.write_text(content)
        collect._quar_new.clear()
        with patch.object(collect, "OUT", out), patch.object(collect, "QUARENTENA", root / "quarentena.json"):
            collect.merge_save([])
        return out

    def test_corrupt_data_file_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(Exception):
                self.run_merge(Path(d), '{"events": [')
            self.assertEqual((Path(d) / "site" / "data.json").read_text(), '{"events": [')

    def test_filtered_old_news_goes_to_quarantine_and_approval_keeps_it(self):
        ev = {"date": "2026-01-02", "kind": "noticia", "title": "Webinar sobre ciberataque em Portugal",
              "source": "RTP", "url": "https://x.pt/a"}
        with tempfile.TemporaryDirectory() as d:
            j = json.loads(self.run_merge(Path(d), json.dumps({"events": [ev]})).read_text())
            self.assertEqual([q["title"] for q in j["quarentena"]], [ev["title"]])
        with tempfile.TemporaryDirectory() as d, patch.object(collect, "APROV", {(ev["date"], collect._norm(ev["title"]))}):
            j = json.loads(self.run_merge(Path(d), json.dumps({"events": [ev]})).read_text())
            self.assertEqual(len(j["events"]), 1)

    def test_broken_curation_file_stops_the_run(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "curadoria.json").write_text("{")
            with patch.object(collect, "ROOT", Path(d)), self.assertRaises(ValueError):
                collect._load_excl()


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
