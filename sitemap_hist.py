#!/usr/bin/env python3
"""Histórico a partir dos sitemaps que os próprios jornais publicam. Só executado à mão.

1. recolher: por jornal (um fio cada, sites diferentes em paralelo, pedidos espaçados),
   lista os artigos do período, fica com os endereços com palavras de ciberincidente,
   abre-os e lê título e data de publicação. Guarda em .sitemap_cache/<site>.json (retomável).
2. juntar: passa tudo por collect.make_event (mesmos filtros, curadoria e quarentena) e grava.

Uso: python3 sitemap_hist.py recolher 2025-01-01 2025-12-31 [site,site]
     python3 sitemap_hist.py juntar   2025-01-01 2025-12-31
"""
import html, json, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request
from calendar import monthrange
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import collect

CACHE = Path(__file__).parent / ".sitemap_cache"
UA = "CiberRadar/1.0 (projeto pessoal sem fins comerciais; leitura de dados publicos)"
SITES = {   # chave: (fonte, índice de sitemaps, segundos entre pedidos)
    # Expresso e SIC ficam de fora: recusam (403) a leitura de artigos por programas.
    "publico": ("Público", "https://www.publico.pt/sitemaps/sitemapindex.xml", 1),
    "dn": ("Diário de Notícias", "https://www.dn.pt/sitemap.xml", 1),
    "jn": ("Jornal de Notícias", "https://www.jn.pt/feed/sitemap.xml", 1),
    "tsf": ("TSF", "https://www.tsf.pt/feed/sitemap.xml", 1),
    "eco": ("ECO", "https://eco.sapo.pt/sitemap.xml", 1),
    "negocios": ("Jornal de Negócios", "https://www.jornaldenegocios.pt/sitemap", 1),
    "pplware": ("Pplware", "https://pplware.sapo.pt/sitemap.xml", 10),   # crawl-delay do robots.txt
}
SLUG = re.compile(r"ciber|ransom|informatic[oa]s?\b|hacker|phishing|malware|"
                  r"(fuga|violacao|roubo|vazamento)-(de-)?dados|dados-(pessoais-)?(roubados|expostos)")


def plano(s):
    s = urllib.parse.unquote(s)
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()


def get(url, tries=3):
    # endereços com acentos (DN) têm de ir codificados
    url = urllib.parse.quote(url, safe=":/?&=%#+,;@~!$'()*")
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read(20_000_000).decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or k == tries - 1:
                raise
            time.sleep(30 * (k + 1))
        except Exception:
            if k == tries - 1:
                raise
            time.sleep(5)


def locs(xml):
    return [html.unescape(x) for x in re.findall(r"<loc>\s*(?:<!\[CDATA\[)?\s*([^<\]\s]+)", xml)]


def periodo(url):
    """(primeiro dia, último dia) que um sitemap cobre, ou None se não tiver data no endereço."""
    m = (re.search(r"yyyy=(\d{4})&mm=(\d{1,2})&dd=(\d{1,2})", url) or
         re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})\.xml", url))
    if m:
        d = date(*map(int, m.groups()))
        return d, d
    m = re.search(r"/(\d{4})-(\d{1,2})\.xml", url) or re.search(r"posttype-post\.(\d{4})(\d{2})\.xml", url)
    if m:
        y, mo = map(int, m.groups())
        return date(y, mo, 1), date(y, mo, monthrange(y, mo)[1])
    m = re.search(r"posttype-post\.(\d{4})\.xml", url)
    if m:
        return date(int(m.group(1)), 1, 1), date(int(m.group(1)), 12, 31)
    return None


def ler_artigo(page, url=""):
    """(título, data de publicação). A data do endereço (Público, Expresso) serve de recurso."""
    title = day = ""
    for bloco in re.findall(r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", page, re.S):
        try:
            j = json.loads(bloco)
        except Exception:
            continue
        for o in (j if isinstance(j, list) else j.get("@graph", [j]) if isinstance(j, dict) else []):
            if isinstance(o, dict) and "Article" in json.dumps(o.get("@type", "")):
                title = title or str(o.get("headline") or "")
                day = day or str(o.get("datePublished") or "")[:10]
    if not title:
        m = (re.search(r'property="og:title"[^>]*content="([^"]+)"', page) or
             re.search(r'content="([^"]+)"[^>]*property="og:title"', page) or re.search(r"<title[^>]*>([^<]+)", page))
        title = m.group(1) if m else ""
    ok = lambda d: bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", d or ""))
    if not ok(day):
        m = (re.search(r'published_time"[^>]*content="(\d{4}-\d{2}-\d{2})', page) or
             re.search(r'"datePublished"\s*:\s*"(\d{4}-\d{2}-\d{2})', page))
        day = m.group(1) if m else ""
    if not ok(day):
        m = re.search(r"/(\d{4})[/-](\d{2})[/-](\d{2})[/-]", url)
        day = "-".join(m.groups()) if m else ""
    return re.sub(r"\s+", " ", html.unescape(html.unescape(title))).strip(), day


def recolher(site, d0, d1):
    fonte, indice, pausa = SITES[site]
    f = CACHE / f"{site}.json"
    st = json.loads(f.read_text()) if f.exists() else {"mapas": {}, "artigos": {}}
    try:
        mapas = [u for u in locs(get(indice)) if (p := periodo(u)) and p[0] <= d1 and p[1] >= d0]
    except Exception as e:
        return f"{site}: índice falhou ({str(e)[:60]})"
    falhas = 0
    for i, u in enumerate(mapas):
        if u in st["mapas"]:
            continue
        time.sleep(pausa)
        try:
            urls = locs(get(u))
        except Exception:
            falhas += 1
            continue
        cand = sorted({x for x in urls if SLUG.search(plano(x.split("//", 1)[-1]))})
        completo = True
        for x in cand:
            if x in st["artigos"]:
                continue
            time.sleep(pausa)
            try:
                st["artigos"][x] = ler_artigo(get(x, 2), x)
            except urllib.error.HTTPError as e:
                if e.code in (404, 410):
                    st["artigos"][x] = ("", "")
                else:
                    completo, falhas = False, falhas + 1
            except Exception:
                completo, falhas = False, falhas + 1
        if completo:
            st["mapas"][u] = [len(urls), len(cand)]
        if i % 20 == 0:
            f.write_text(json.dumps(st, ensure_ascii=False))
            print(f"{site} {i + 1}/{len(mapas)} artigos {len(st['artigos'])} falhas {falhas}", flush=True)
    f.write_text(json.dumps(st, ensure_ascii=False))
    sem = sum(1 for t, d in st["artigos"].values() if not (t and d))
    return (f"{site}: {len(st['mapas'])}/{len(mapas)} sitemaps, {sum(v[0] for v in st['mapas'].values())} endereços, "
            f"{len(st['artigos'])} candidatos lidos, {sem} sem título/data, {falhas} falhas")


def eventos(d0, d1):
    for site, (fonte, _, _) in SITES.items():
        f = CACHE / f"{site}.json"
        if not f.exists():
            continue
        for url, (t, d) in json.loads(f.read_text())["artigos"].items():
            if t and d0.isoformat() <= d <= d1.isoformat():
                ev = collect.make_event(t, url, d, fonte)
                if ev:
                    yield ev


if __name__ == "__main__":
    modo, d0, d1 = sys.argv[1], date.fromisoformat(sys.argv[2]), date.fromisoformat(sys.argv[3])
    CACHE.mkdir(exist_ok=True)
    if modo == "recolher":
        sites = sys.argv[4].split(",") if len(sys.argv) > 4 else list(SITES)
        with ThreadPoolExecutor(len(sites)) as ex:
            for r in ex.map(lambda s: recolher(s, d0, d1), sites):
                print("FIM", r, flush=True)
    else:
        evs = list(eventos(d0, d1))
        print("aceites:", len(evs), "| para quarentena:", len(collect._quar_new))
        collect.merge_save(evs)
