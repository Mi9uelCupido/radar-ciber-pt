#!/usr/bin/env python3
"""Preenche o histórico (anos sem cobertura no Google Notícias) com a API pública
de pesquisa de texto do Arquivo.pt (https://arquivo.pt/textsearch).

- Só executado à mão (histórico); a Action não o corre.
- Data do artigo = data no URL (/AAAA/MM/DD/), NÃO o tstamp (que é a captura).
  Sites cujo URL não traz a data ficam de fora (preferimos perder a ter datas erradas).
- Passa por make_event(): mesmos filtros, curadoria e quarentena que o resto.
- Ritmo educado: 1 pedido/segundo, estado em .arquivo_state.json (retomável).
"""
import json, re, sys, time, urllib.parse, urllib.request
from pathlib import Path

import collect

ROOT = Path(__file__).parent
STATE = ROOT / ".arquivo_state.json"
UA = "CiberRadar/1.0 (projeto pessoal sem fins comerciais; leitura de dados publicos)"

# site -> nome da fonte aceite (ALLOW_SRC). Só sites cujo URL traz a data de publicação
# (medido em 2018: DN, JN, RTP, TSF, Tek, Negócios, Visão e SÁBADO não trazem; o tstamp do
# Arquivo.pt é a data da captura e daria datas erradas).
SITES = {
    "publico.pt": "Público",
    "observador.pt": "Observador",
    "expresso.pt": "Expresso",
    "eco.sapo.pt": "ECO",
    "rr.sapo.pt": "Renascença",
    "sicnoticias.pt": "SIC Notícias",
    "visao.sapo.pt": "Visão",
}
TERMS = ["ciberataque", "ataque informático", "ransomware", "fuga de dados", "phishing",
         "hackers", "violação de dados", "pirata informático", "dados roubados", "malware"]
PAGES = 4   # até 4 páginas de 50 resultados por pesquisa
DATE_URL = re.compile(r"/(20[012]\d)[/-](0[1-9]|1[0-2])[/-](0[1-9]|[12]\d|3[01])(?:[/-]|\b)")
BAD_TITLE = re.compile(r"[\x00-\x08\x0e-\x1f]|[ÃÂ][\x80-\xbf]|‹|ì½")


def query(site, term, year, max_items=50, offset=0):
    q = urllib.parse.urlencode({
        "q": term, "from": f"{year}0101000000", "to": f"{year}1231235959",
        "maxItems": max_items, "offset": offset, "siteSearch": site, "type": "html",
        "fields": "title,tstamp,originalURL,linkToArchive,linkToNoFrame", "dedupValue": 1,
        "dedupField": "url"})
    req = urllib.request.Request("https://arquivo.pt/textsearch?" + q, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r).get("response_items", [])


def to_event(it, source):
    url = it.get("originalURL") or ""
    m = DATE_URL.search(url)
    title = (it.get("title") or "").strip()
    if not m or not title or BAD_TITLE.search(title):
        return None
    day = "-".join(m.groups())
    if day > time.strftime("%Y-%m-%d"):
        return None
    # remove sufixos tipo " | PÚBLICO", " - Observador"
    title = re.sub(r"\s*[|\-–]\s*(PÚBLICO|Observador|Expresso|DN|Notícias|TSF|ECO|SÁBADO|Visão|Jornal.*|RTP.*|SIC.*|CNN.*|Tek.*)\s*$", "", title).strip()
    link = it.get("linkToArchive") or ""
    if not link.startswith("https://"):
        return None
    return collect.make_event(title, link, day, source)


def main(years, dry=False):
    st = json.loads(STATE.read_text()) if STATE.exists() else {}
    events, raw_n, total_ok = [], 0, 0
    for y in years:
        for site, src in SITES.items():
            for term in TERMS:
                key = f"{y}|{site}|{term}"
                if key in st:
                    continue
                n_items = n_ok = 0
                failed = False
                for pg in range(PAGES):
                    try:
                        items = query(site, term, y, offset=pg * 50)
                    except Exception as e:
                        print("falhou", key, pg, e, file=sys.stderr)
                        time.sleep(5)
                        failed = True
                        break
                    n_items += len(items)
                    got = [e for e in (to_event(i, src) for i in items) if e]
                    n_ok += len(got)
                    events += got
                    time.sleep(1)
                    if len(items) < 50:
                        break
                raw_n += n_items
                if failed:
                    continue
                st[key] = [n_items, n_ok]
                STATE.write_text(json.dumps(st))
                print(f"{key}: {n_items} resultados, {n_ok} aceites", flush=True)
            if not dry and events:   # grava já: o estado só conta o que está guardado
                collect.merge_save(events)
                total_ok += len(events)
                events = []
    print(f"total bruto {raw_n} | aceites {total_ok + len(events)} | quarentena {len(collect._quar_new)}")
    if not dry and events:
        collect.merge_save(events)
    return events


if __name__ == "__main__":
    ys = [int(a) for a in sys.argv[1:] if a.isdigit()] or [2018, 2019, 2020, 2021]
    main(ys, dry="--dry" in sys.argv)
