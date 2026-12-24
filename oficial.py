"""Atualiza sozinho os números oficiais do CERT.PT (site/cert-pt.json) a partir das notícias.

Quando a recolha vê um título sobre incidentes do CERT.PT/CNCS, abre o artigo e procura
"em AAAA ... N incidentes". Regras para não aceitar disparates:
  - a frase tem de referir o CERT.PT ou o CNCS e não pode ser sobre deteção automática incluída;
  - o total de um ano só é aceite a partir do ano seguinte; durante o ano só com "até <dia> de <mês>";
  - o valor tem de ficar entre 0,6 e 2,5 vezes o do ano anterior e, se a notícia der a
    percentagem face ao ano anterior, bater certo com ela (2 pontos de margem);
  - valores vindos do relatório do CNCS nunca são alterados.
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


def extrair(txt, publicado):
    """[(ano, total, "DD/MM" ou "", percentagem ou None)] afirmados no texto."""
    out, ano_pub = [], int(publicado[:4])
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
        if (ano == ano_pub and not parcial) or ano > ano_pub or ano < ano_pub - 1:
            continue
        p = re.search(r"(mais|aumento de(?: cerca de)?|menos)\s+(\d{1,3})\s?%", f)
        out.append((ano, total, parcial, (-1 if p.group(1) == "menos" else 1) * int(p.group(2)) if p else None))
    return out


def aceitar(j, ano, total, parcial, perc, url, fonte, dia):
    y, serie, origem = str(ano), j["serie"], j["origem"]
    antes = serie.get(str(ano - 1))
    if not antes or origem.get(y) == "relatorio" or str(ano - 1) in j.get("parcial", {}):
        return False
    if perc is not None and abs((total / antes - 1) * 100 - perc) > 2:
        return False
    if not parcial and not 0.6 <= total / antes <= 2.5 or total / antes > 2.5:
        return False
    if y in serie:
        velho = j.get("parcial", {}).get(y, "")
        if not velho:                       # já há total final: não mexer
            return False
        if parcial and (parcial[3:] + parcial[:2] <= velho[3:] + velho[:2] or total < serie[y]):
            return False
    serie[y], origem[y] = total, "declaracao"
    j.setdefault("parcial", {}).pop(y, None)
    if parcial:
        j["parcial"][y] = parcial
    j.setdefault("fontes_extra", {})[y] = {"fonte": f"CNCS, citado por {fonte} em {dia}", "url": url, "auto": True}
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
