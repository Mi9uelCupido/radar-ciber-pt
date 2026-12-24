"""Atualiza sozinho os incidentes anuais do CERT.PT quando sai o relatório do CNCS.

O site do CNCS costuma recusar programas, por isso lê-se a notícia sobre o relatório.
Regras para não aceitar disparates:
  - o artigo tem de falar do relatório (Riscos e Conflitos / relatório de cibersegurança);
  - só o total do ano anterior ao da notícia, nunca valores parciais ("até dia X");
  - a frase tem de referir o CERT.PT ou o CNCS e não pode incluir a deteção automática;
  - o valor tem de ficar entre 0,6 e 2,5 vezes o anterior e bater certo com a percentagem,
    quando a notícia a dá; valores de um relatório nunca são alterados; os que o CNCS deu à
    imprensa (2025 e 2026) são substituídos quando o relatório sair.
Nos anos seguintes, sem relatório a página mostra só as ocorrências que encontrámos.
"""
import html, json, re
from pathlib import Path

CERT = Path(__file__).parent / "site" / "cert-pt.json"
MESES = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split()
TITULO = re.compile(r"(cert\.pt|cncs|centro nacional de ciberseguran|incidentes de (ciber)?seguran).*", re.I)
_vistos = []   # (título, endereço, dia, fonte) desta recolha


def ver(titulo, url, dia, fonte):
    if TITULO.search(titulo or "") and re.search(r"incidente|registou", titulo, re.I) \
            and (url or "").startswith("https://") and "news.google.com" not in url:
        _vistos.append((titulo, url, dia, fonte))


def texto(pagina):
    pagina = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", pagina)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", pagina)))


RELATORIO = re.compile(r"riscos (&|e) conflitos|relat[óo]rio[^.]{0,40}ciberseguran", re.I)


def extrair(txt, publicado):
    """[(ano, total, "DD/MM" ou "", percentagem ou None)] afirmados no texto."""
    out, ano_pub = [], int(publicado[:4])
    if not RELATORIO.search(txt):
        return out
    for f in re.split(r"(?<=[a-zà-ÿ\"”)])\. |(?<=\d)\. (?=[A-ZÀ-Ý])", txt):
        if not re.search(r"cert\.pt|centro nacional de ciberseguran|\bcncs\b", f, re.I):
            continue
        if re.search(r"(incluindo|contando|com) (a |as )?(dete[cç]|fontes) autom", f, re.I):
            continue
        n = (re.search(r"\b(\d{1,2}[.\u00a0 ]\d{3})\s+incidentes", f) or
             re.search(r"incidentes.{0,80}?total de\s+(\d{1,2}[.\u00a0 ]?\d{3})\b", f))
        a = re.search(r"\b[Ee]m (20\d\d)\b", f)
        if not (n and a):
            continue
        ano, total = int(a.group(1)), int(re.sub(r"\D", "", n.group(1)))
        ate = re.search(r"até (?:ao dia |a )?(\d{1,2}) de (%s)" % "|".join(MESES), f, re.I)
        parcial = f"{int(ate.group(1)):02d}/{MESES.index(ate.group(2).lower()) + 1:02d}" if ate else ""
        if parcial or ano != ano_pub - 1:
            continue
        p = re.search(r"(mais|aumento de(?: cerca de)?|menos)\s+(\d{1,3})\s?%", f)
        out.append((ano, total, parcial, (-1 if p.group(1) == "menos" else 1) * int(p.group(2)) if p else None))
    return out


def aceitar(j, ano, total, parcial, perc, url, fonte, dia):
    y, serie = str(ano), j["serie"]
    anteriores = [int(k) for k in serie if int(k) < ano]
    if parcial or not anteriores or (y in serie and j["origem"].get(y) != "declaracao"):
        return False
    base = max(anteriores)
    razao = total / serie[str(base)]
    saltos = ano - base
    if not 0.6 ** saltos <= razao <= 2.5 ** saltos:
        return False
    if saltos == 1 and perc is not None and abs((razao - 1) * 100 - perc) > 2:
        return False
    serie[y], j["origem"][y] = total, "relatorio"   # substitui o valor dado antes à imprensa
    j.get("parcial", {}).pop(y, None)
    j.setdefault("fontes_extra", {})[y] = {"fonte": f"Relatório do CNCS, citado por {fonte} em {dia}", "url": url}
    return True


def correr(get):
    if not _vistos:
        return
    j, mudou = json.loads(CERT.read_text()), False
    lidos = j.setdefault("lidos", [])
    for titulo, url, dia, fonte in _vistos[:5]:
        if url in lidos:
            continue
        try:
            txt = texto(get(url).decode("utf-8", "replace"))
        except Exception as e:
            print(f"oficial: não consegui ler {url[:80]}: {type(e).__name__}")
            continue
        lidos.append(url)
        for ano, total, parcial, perc in extrair(txt, dia):
            if aceitar(j, ano, total, parcial, perc, url, fonte, dia):
                print(f"oficial: {ano} = {total} {parcial}")
        mudou = True
    if mudou:
        j["lidos"] = lidos[-60:]
        CERT.write_text(json.dumps(j, ensure_ascii=False, indent=1))
