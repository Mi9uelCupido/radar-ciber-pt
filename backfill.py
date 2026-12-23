#!/usr/bin/env python3
"""Preenche o histórico: pesquisa o Google Notícias mês a mês (intitle:, SEM
site:, porque site: faz o Google ignorar after:/before:), filtra pelas fontes
aceites (collect.ALLOW_SRC) e junta a site/data.json.

Uso:  python3 backfill.py INICIO FIM [--dry]     (ex.: 2019-01 2026-12)
Retoma automaticamente (estado em .backfill_state.json, ignorado pelo git).
"""
import json, sys, time
from datetime import date
from pathlib import Path

import collect

STATE = Path(__file__).parent / ".backfill_state.json"
SITES = ("publico.pt expresso.pt observador.pt rtp.pt sicnoticias.pt cnnportugal.iol.pt "
         "dn.pt jn.pt eco.sapo.pt jornaldenegocios.pt jornaleconomico.sapo.pt "
         "dinheirovivo.pt sabado.pt rr.pt tsf.pt visao.pt tek.sapo.pt "
         "pplware.sapo.pt itsecurity.pt tugatech.com.pt").split()
GROUPS = [
    'intitle:ciberataque OR intitle:ransomware OR intitle:"ataque informático"',
    'intitle:"fuga de dados" OR intitle:"violação de dados" OR intitle:hackers OR intitle:phishing',
]


def months(a, b):
    y, m = map(int, a.split("-")); y2, m2 = map(int, b.split("-"))
    while (y, m) <= (y2, m2):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def main():
    a, b = sys.argv[1], sys.argv[2]
    dry = "--dry" in sys.argv
    done = set(json.loads(STATE.read_text())) if STATE.exists() and not dry else set()
    batch, fails = [], 0
    for y, m in months(a, b):
        start = date(y, m, 1)
        end = date(y + (m == 12), 1 if m == 12 else m + 1, 1)
        for gi, g in enumerate(GROUPS):
            key = f"{y}-{m:02d}-{gi}"
            if key in done:
                continue
            q = f"({g}) after:{start} before:{end}"   # sem site:, que anula as datas
            ev = collect.news_events(q)
            if ev is None:                      # falha: uma repetição
                time.sleep(20)
                ev = collect.news_events(q)
            if ev is None:
                fails += 1
                print(f"{key}: FALHOU", flush=True)
                if fails >= 3:
                    print("3 falhas seguidas: a parar (possível bloqueio)."); break
                continue
            fails = 0
            batch += ev
            done.add(key)
            warn = "  <-- possível limite de ~100 resultados" if len(ev) >= 60 else ""
            print(f"{key}: {len(ev)} notícias{warn}", flush=True)
            time.sleep(2.5)
        else:
            if not dry and len(batch) >= 30:
                collect.merge_save(batch); batch = []
                STATE.write_text(json.dumps(sorted(done)))
            continue
        break
    if not dry:
        if batch:
            collect.merge_save(batch)
        STATE.write_text(json.dumps(sorted(done)))
    else:
        for e in sorted(batch, key=lambda e: e["date"])[:12]:
            print("  ", e["date"], e["title"][:80], "|", e["source"])
        print("dry-run: nada gravado;", len(batch), "notícias")


if __name__ == "__main__":
    main()
