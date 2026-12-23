#!/usr/bin/env python3
"""Verificação leve e respeitadora do site oficial do CNCS (www.cncs.gov.pt).

Objetivo: detetar se saiu um relatório "Riscos & Conflitos" novo (a série anual
de incidentes do CERT.PT vive nesses PDFs). Os números NÃO são extraídos
automaticamente: um relatório novo só liga um aviso, e a série em
site/cert-pt.json é atualizada e verificada à mão.

Boas práticas: respeita o robots.txt, identifica-se, aceita cookies como um
cliente normal, faz poucos pedidos e no máximo 1 verificação por
CNCS_MIN_INTERVAL_H horas. NÃO tenta contornar verificações anti-bot
(dyn.cncs.gov.pt exige JavaScript e fica de fora de propósito).
"""
import http.cookiejar, json, re, time, urllib.request, urllib.robotparser
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).parent
SITE = ROOT / "site"
STATUS = SITE / "cncs-status.json"
CERT = SITE / "cert-pt.json"
BASE = "https://www.cncs.gov.pt"
UA = "CiberRadar/1.0 (projeto pessoal sem fins comerciais; leitura de dados publicos)"
CNCS_MIN_INTERVAL_H = 24     # mudar para 0.5 se se quiser mesmo de 30 em 30 min
CNCS_RETRY_H = 12            # após uma falha (bloqueio/anti-bot), esperar mais, não insistir
PAGES = ("/pt/observatorio/",)


def _opener():
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    op.addheaders = [("User-Agent", UA), ("Accept-Language", "pt-PT,pt;q=0.9")]
    return op


def _now():
    return datetime.now(timezone.utc)


def _recent(prev):
    try:
        t = datetime.strptime(prev["checked"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)
        h = CNCS_MIN_INTERVAL_H if prev.get("ok") else CNCS_RETRY_H
        return (_now() - t).total_seconds() < h * 3600
    except Exception:
        return False


def run():
    prev = {}
    if STATUS.exists():
        try:
            prev = json.loads(STATUS.read_text())
        except Exception:
            pass
    if _recent(prev):
        print("cncs: verificado recentemente, a saltar")
        return prev

    st = {"checked": _now().strftime("%Y-%m-%dT%H:%MZ"), "ok": False}
    try:
        op = _opener()
        rp = urllib.robotparser.RobotFileParser()
        rp.parse(op.open(BASE + "/robots.txt", timeout=40).read().decode("utf-8", "replace").splitlines())
        known = 0
        try:
            known = int(json.loads(CERT.read_text()).get("relatorio_ano", 0))
        except Exception:
            pass
        years = set()
        for p in PAGES:
            if not rp.can_fetch(UA, BASE + p):
                st["error"] = "robots.txt não permite " + p
                break
            time.sleep(2)
            html = op.open(BASE + p, timeout=40).read().decode("utf-8", "replace")
            years |= {int(y) for y in re.findall(r"riscosconflitos(20\d{2})[\w-]*\.pdf", html)}
        if years:
            latest = max(years)
            st.update(ok=True, ultimo_relatorio=latest,
                      conhecido=known, novo_relatorio=latest > known)
        elif "error" not in st:
            st["error"] = "sem ligações a relatórios na página (estrutura mudou ou desafio anti-bot)"
    except Exception as e:  # nunca deve partir a recolha de notícias
        st["error"] = f"{type(e).__name__}: {str(e)[:120]}"
    STATUS.write_text(json.dumps(st, ensure_ascii=False, indent=1))
    print("cncs:", st)
    return st


if __name__ == "__main__":
    run()
