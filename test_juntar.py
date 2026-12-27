import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import collect


class JuntarTests(unittest.TestCase):
    def test_junta_grupos_na_data_mais_antiga(self):
        ev = [{"date": "2022-02-01", "title": "A", "g": "1", "gd": "2022-02-01"},
              {"date": "2022-03-01", "title": "B", "g": "2", "gd": "2022-03-01"},
              {"date": "2022-03-02", "title": "C", "g": "2", "gd": "2022-03-01"}]
        with tempfile.TemporaryDirectory() as d:
            Path(d, "curadoria.json").write_text(json.dumps({"juntar": [[["2022-02-01", "A"], ["2022-03-01", "B"]]]}))
            with mock.patch.object(collect, "ROOT", Path(d)):
                collect.juntar(ev)
        self.assertEqual({(e["g"], e["gd"]) for e in ev}, {("1", "2022-02-01")})


    def test_titulo_com_entidades_html(self):
        ev = [{"date": "2022-02-01", "title": 'O "A"', "g": "1", "gd": "2022-02-01"},
              {"date": "2022-02-02", "title": "B", "g": "2", "gd": "2022-02-02"}]
        with tempfile.TemporaryDirectory() as d:
            Path(d, "curadoria.json").write_text(json.dumps(
                {"juntar": [[["2022-02-01", "O &quot;A&quot;"], ["2022-02-02", "B"]]]}))
            with mock.patch.object(collect, "ROOT", Path(d)):
                collect.juntar(ev)
        self.assertEqual(len({e["g"] for e in ev}), 1)


if __name__ == "__main__":
    unittest.main()
