#!/usr/bin/env python3
"""Recolhe incidentes de cibersegurança reportados publicamente em Portugal.

Fontes: ransomware.live (país=PT) e Google Notícias RSS (títulos/ligações).
Produz site/data.json. Acumula: nunca apaga eventos já recolhidos (os RSS só
mostram o passado recente). Só stdlib.
"""
import json, re, sys, time, urllib.error, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).parent
OUT = ROOT / "site" / "data.json"
UA = {"User-Agent": "Mozilla/5.0 (cyber-calendar-pt; coleta pessoal)"}

QUERIES = [
    "ciberataque Portugal",
    "ataque informático Portugal",
    "ransomware Portugal",
    "fuga de dados Portugal",
    "ciberataque empresa portuguesa",
    "CNCS incidente cibersegurança",
]
KW = re.compile(r"ciberataque|ciber-ataque|ataque inform|ransomware|fuga de dados|"
                r"violação de dados|dados expostos|hackers?\b|pirata inform|"
                r"phishing|burla digital|incidente de ciberseguran|malware|"
                r"vazamento|ataque de negação", re.I)
PT_HINT = re.compile(r"portug|lisboa|porto\b|\bcncs\b|câmara municipal|hospital|"
                     r"\bsns\b|\bmeo\b|\bnos\b|vodafone|\bedp\b|ctt\b|\bcgd\b|"
                     r"caixa geral|millennium|\bbcp\b|novo banco|altice|\btap\b|"
                     r"impresa|\.pt\b|polícia judiciária|\bpj\b|junta de freguesia|"
                     r"autarquia|universidade", re.I)
# Só Portugal: notícias sobre outros países/UE só passam se o título também
# referir algo português. Agendas e conteúdos que não são incidentes caem.
FOREIGN = re.compile(r"união europeia|\bUE\b|comissão europeia|parlamento europeu|"
                     r"europol|enisa|estados unidos|\beua\b|china|chinês|chineses|"
                     r"rússia|russo|ucrânia|israel|irão|coreia|índia|japão|brasil|"
                     r"reino unido|frança|alemanha|espanha|itália|holanda|polónia",
                     re.I)
NOISE = re.compile(r"vai marcar o dia|o que marca|\bagenda\b|para que serve|webinar|"
                   r"conferência|workshop|cursos? (de|gratuit)|\bformação\b|"
                   r"candidaturas|prémio|como se proteger|\bdicas\b|\bguia\b", re.I)


def keep_title(title):
    """Filtro só por título; usado na recolha e ao reavaliar registos antigos."""
    if NOISE.search(title):
        return False
    if FOREIGN.search(title) and not PT_HINT.search(title):
        return False
    return True


def get(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def iso_day(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d")


def from_news():
    events = []
    for q in QUERIES:
        url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(q) +
               "&hl=pt-PT&gl=PT&ceid=PT:pt-150")
        try:
            raw = get(url)
            # Mitigação XXE/billion-laughs sem dependências: um RSS legítimo
            # não declara DOCTYPE nem entidades; rejeitar se aparecerem.
            if re.search(rb"<!\s*(DOCTYPE|ENTITY)", raw, re.I):
                raise ValueError("XML com DOCTYPE/ENTITY rejeitado")
            root = ET.fromstring(raw)
        except Exception as e:  # uma fonte em baixo não deve parar as outras
            print(f"aviso: RSS '{q}' falhou: {e}", file=sys.stderr)
            continue
        for it in root.iter("item"):
            title = (it.findtext("title") or "").strip()
            link = (it.findtext("link") or "").strip()
            pub = it.findtext("pubDate")
            src = it.find("source")
            src_name = (src.text if src is not None else "") or ""
            src_url = (src.get("url") if src is not None else "") or ""
            if not (title and link and pub and link.startswith("https://")):
                continue
            if not KW.search(title) or not keep_title(title):
                continue
            if not (src_url.rstrip("/").endswith(".pt") or ".pt/" in src_url
                    or PT_HINT.search(title)):
                continue
            events.append({
                "date": iso_day(parsedate_to_datetime(pub)),
                "kind": "noticia",
                "title": title,
                "source": src_name,
                "url": link,
            })
        time.sleep(1)
    return events


def from_ransomware():
    data = None
    for attempt in (1, 2):  # API: limite de 1 pedido/minuto
        try:
            data = json.loads(get("https://api.ransomware.live/v2/countryvictims/PT"))
            break
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt == 1:
                time.sleep(65)
                continue
            print(f"aviso: ransomware.live falhou: {e}", file=sys.stderr)
            return []
        except Exception as e:
            print(f"aviso: ransomware.live falhou: {e}", file=sys.stderr)
            return []
    if not isinstance(data, list):  # ex.: {"message": "1 per 1 minute"}
        print(f"aviso: resposta inesperada de ransomware.live: {str(data)[:80]}",
              file=sys.stderr)
        return []
    events = []
    for v in data:
        d = (v.get("discovered") or "")[:10]
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
            continue
        sector = (v.get("description") or "").split("|")[0].strip()
        sector = re.sub(r"\s*[·•].*$", "", sector)[:60] or "setor n/d"
        grupo = str(v.get("group_name") or "?")[:40]
        events.append({
            "date": d,
            "kind": "ransomware",
            # sem nome da vítima: alegação de criminosos, por verificar
            "title": f"Alegada vítima de ransomware (setor: {sector}) reivindicada por {grupo}",
            "source": "ransomware.live",
            "url": "https://www.ransomware.live/",
        })
    return events


def main():
    old = []
    if OUT.exists():
        try:
            old = json.loads(OUT.read_text()).get("events", [])
        except Exception:
            pass
    new = from_news() + from_ransomware()
    seen, merged = set(), []
    # reavalia notícias já guardadas com o filtro atual (limpa falsos positivos antigos)
    old = [e for e in old if e.get("kind") != "noticia" or keep_title(e["title"])]
    for e in old + new:
        key = (e["date"], e["kind"], e["title"])
        if key in seen:
            continue
        seen.add(key)
        merged.append(e)
    merged.sort(key=lambda e: (e["date"], e["kind"], e["title"]), reverse=True)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "events": merged,
    }, ensure_ascii=False, indent=1))
    print(f"{len(new)} recolhidos agora, {len(merged)} no total -> {OUT}")


if __name__ == "__main__":
    main()
