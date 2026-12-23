#!/usr/bin/env python3
"""Histórico via Arquivo.pt para sites cujo URL NÃO traz a data.

A data de publicação lê-se da página arquivada (JSON-LD datePublished, meta
article:published_time ou <time datetime>). Se a página não a trouxer, o artigo
fica de fora (preferimos perder a ter uma data errada).

- Só passa para a página quem já passou KW + filtros de título (poupa pedidos).
- Cache de datas em .datas_cache.json; estado retomável em .arquivo_datas_state.json.
- Só executado à mão; a Action não o corre. Não correr em paralelo com arquivo.py
  (ambos escrevem em data.json).
"""
import json, re, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import arquivo
import collect

ROOT = Path(__file__).parent
STATE = ROOT / ".arquivo_datas_state.json"
CACHE = ROOT / ".datas_cache.json"

SITES = {
    "dn.pt": "Diário de Notícias",
    "jn.pt": "Jornal de Notícias",
    "tsf.pt": "TSF",
    "rtp.pt": "RTP",
    "sabado.pt": "SÁBADO",
    "jornaldenegocios.pt": "Jornal de Negócios",
    "tek.sapo.pt": "Tek Notícias",
    "cnnportugal.iol.pt": "CNN Portugal",
    "tvi24.iol.pt": "TVI",
    "jornaleconomico.sapo.pt": "Jornal Económico",
    "dinheirovivo.pt": "Dinheiro Vivo",
    "pplware.sapo.pt": "Pplware",
}

DATE_PATTERNS = [
    re.compile(r'"datePublished"\s*:\s*"(\d{4}-\d{2}-\d{2})'),
    re.compile(r'article:published_time"?\s+content="(\d{4}-\d{2}-\d{2})'),
    re.compile(r'content="(\d{4}-\d{2}-\d{2})[^"]*"\s+(?:property|name|itemprop)="(?:article:published_time|datePublished)"'),
    re.compile(r'itemprop="datePublished"[^>]*content="(\d{4}-\d{2}-\d{2})'),
    re.compile(r'<meta[^>]+name="(?:date|DC\.date\.issued|dcterms\.created)"[^>]+content="(\d{4}-\d{2}-\d{2})'),
    re.compile(r'<time[^>]+datetime="(\d{4}-\d{2}-\d{2})'),
]
TODAY = time.strftime("%Y-%m-%d")
WORKERS = 3     # pedidos de página em paralelo (cada um espera 1 s: ~3 pedidos/s no máximo)
PAGE, PAGES = 200, 2   # pesquisa: até 2 páginas de 200 resultados


def page_date(nf_url, tstamp):
    req = urllib.request.Request(nf_url, headers={"User-Agent": arquivo.UA})
    for attempt in (1, 2, 3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                html = r.read(400_000).decode("utf-8", "replace")
            break
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and attempt < 3:   # serviço público: recuar, não insistir
                time.sleep(30 * attempt)
                continue
            raise
    cap = f"{tstamp[:4]}-{tstamp[4:6]}-{tstamp[6:8]}"
    for pat in DATE_PATTERNS:
        for m in pat.finditer(html):
            d = m.group(1)
            if "2005" <= d[:4] and d <= min(cap, TODAY):   # publicação nunca é posterior à captura
                return d
    return ""


def norm_url(u):
    u = re.sub(r"[?#].*$", "", u or "")
    return re.sub(r"/amp/|/amp$", "/", u).rstrip("/").lower()


NOT_ARTICLE = re.compile(
    r"/(tag|tags|tema|temas|topico|topicos|etiqueta|palavra|autor|autores|pesquisa|search|"
    r"arquivo|especial|dossier|rss|feed|videos?|galerias?|podcasts?|programas?)(/|\.html|$)|"
    r"[?&](s|q|search)=", re.I)


def process(item, source, cache):
    title = (item.get("title") or "").strip()
    if not title or arquivo.BAD_TITLE.search(title):
        return None
    if NOT_ARTICLE.search(item.get("originalURL") or ""):
        return None
    t = collect.clean_title(title, source).strip()
    if not collect.KW.search(t) or not collect.keep_title(t, source):
        return None
    url = item.get("originalURL") or ""
    key = norm_url(url)
    if key not in cache:
        try:
            cache[key] = page_date(item.get("linkToNoFrame") or item["linkToArchive"], item["tstamp"])
        except Exception as e:   # falha de rede: não guardar, para tentar de novo noutra execução
            print("   página falhou:", url[:70], str(e)[:40], file=sys.stderr)
            return None
        time.sleep(1)
    day = cache[key]
    link = item.get("linkToArchive") or ""
    if not day or not link.startswith("https://") or day < "2016-01-01":
        return None
    return collect.make_event(t, link, day, source)


def main(years, dry=False):
    st = json.loads(STATE.read_text()) if STATE.exists() else {}
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    events, total, seen_titles = [], 0, set()
    for y in years:
        for site, src in SITES.items():
            for term in arquivo.TERMS:
                key = f"{y}|{site}|{term}"
                if key in st:
                    continue
                n_items = n_ok = 0
                failed = False
                for pg in range(PAGES):
                    try:
                        items = arquivo.query(site, term, y, max_items=PAGE, offset=pg * PAGE)
                    except Exception as e:
                        print("falhou", key, pg, str(e)[:50], file=sys.stderr)
                        time.sleep(5)
                        failed = True
                        break
                    n_items += len(items)
                    todo = []
                    for it in items:
                        tk = collect._norm(it.get("title") or "")
                        if tk in seen_titles:
                            continue
                        seen_titles.add(tk)
                        todo.append(it)
                    with ThreadPoolExecutor(WORKERS) as ex:
                        for ev in ex.map(lambda it: process(it, src, cache), todo):
                            if ev:
                                events.append(ev)
                                n_ok += 1
                    time.sleep(1)
                    if len(items) < PAGE:
                        break
                if failed:
                    continue
                CACHE.write_text(json.dumps(cache))
                st[key] = [n_items, n_ok]
                STATE.write_text(json.dumps(st))
                print(f"{key}: {n_items} resultados, {n_ok} aceites", flush=True)
            if not dry and events:
                collect.merge_save(events)
                total += len(events)
                events = []
    if not dry and events:
        collect.merge_save(events)
        total += len(events)
    print(f"total aceites {total} | quarentena nova {len(collect._quar_new)}")


if __name__ == "__main__":
    ys = [int(a) for a in sys.argv[1:] if a.isdigit()] or [2018, 2019, 2020, 2021]
    main(ys, dry="--dry" in sys.argv)
