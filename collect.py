#!/usr/bin/env python3
"""Recolhe incidentes de cibersegurança reportados publicamente em Portugal.

Fontes: ransomware.live (país=PT) e Google Notícias RSS (títulos/ligações).
Produz site/data.json. Acumula: os RSS só mostram o passado recente. Só a curadoria
(excluir) retira notícias; as que um filtro novo rejeitar vão para quarentena. Só stdlib.
"""
import hashlib
import html
import json, os, re, sys, time, unicodedata, urllib.error, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import classificar
import oficial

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
                r"violação de dados|dados expostos|pirata inform|"
                r"ataques? (de|dos) hackers|ataque hacker|"
                r"hackers? (atacam|atacaram|invadem|invadiram|roubam|roubaram|"
                r"acederam|exigem|exigiram|alvo|dizem|divulgam|anunciam|afirmam|alegam|"
                r"reivindicam|ameaçam|usavam)|hacker (anuncia|afirma|alega|reivindica)|"
                r"dados roubados|roubo de [\w ]{0,25}dados|"
                r"phishing|burla digital|incidente de ciberseguran|malware|"
                r"vazamento|ataque de negação", re.I)
PT_STRONG = re.compile(
    r"portug|lisboa|\bporto\b|\bcncs\b|cert\.pt|\bcgd\b|caixa geral|millennium|\bbcp\b|"
    r"novo banco|altice|\bmeo\b|vodafone|\bedp\b|\bctt\b|impresa|sonae|worten|continente|"
    r"jerónimo martins|\bgalp\b|\bepal\b|\btap\b|\bsns\b|polícia judiciária|\bpj\b|\bgnr\b|"
    r"\bpsp\b|segurança social|autoridade tributária|câmara municipal|junta de freguesia|"
    r"\.pt\b|\bsapo\b|açores|madeira|algarve|coimbra|braga|setúbal|faro\b|aveiro|"
    r"hospital (de|do|da|garcia|amadora)|ministério (da|do|de) |governo português|bai europa|"
    r"\bcredibom\b|"
    # a seguradora: só com maiúscula, e não "programa/cartão de Fidelidade" nem "Fidelidade de clientes"
    r"(?-i:(?<![Dd]e )\bFidelidade\b(?! (?:de|do|da|dos|das|ao|à)\b))", re.I)
# Rótulos de site/secção que os títulos trazem no fim ("... - Internet - SAPO Tek", "... - Portugal"):
# não são sinal de que o assunto é português, por isso saem antes de procurar o sinal.
_LABELS = (r"(?:portugal|país|pais|mundo|economia|tecnologia|internet|última hora|empresas|"
           r"ciência & saúde|vida|séries|desporto|banca & finanças|media|justiça|opinião|"
           r"sociedade|política|lex|start-ups|produtividade e inovação|câmbios|energia|saúde|"
           r"dn|jn|dv|tvi24|rtp notícias|sapo tek|sapo|o jornal económico|o jornal eco|"
           r"jornal de negócios|jornal económico|expresso|público|observador|tsf|sic notícias|"
           r"cnn portugal|visão|sábado|renascença|eco|tek notícias|dinheiro vivo|"
           r"notícias ao minuto|negócios|nascer do sol|computadores|multimédia|apps|mobile|"
           r"negócios|ciência|telecomunicações|segurança|gaming|jogos)")
_SUF = re.compile(r"(?:\s+[-–—|]\s+" + _LABELS + r")+\s*$", re.I)


_MULTI = re.compile(r"\bvodafone\b", re.I)


def has_pt(title):
    """Sinal português no título, ignorando sufixos de site/secção."""
    t = re.sub(r"porto rico", "", _SUF.sub("", title), flags=re.I).strip()
    if FOREIGN.search(t):   # marca multinacional não prova que o caso no estrangeiro é português
        t = _MULTI.sub("", t)
    return bool(PT_STRONG.search(t))
# Só Portugal: um título que refira país/nacionalidade/região estrangeira só passa
# se também tiver um sinal português forte.
FOREIGN = re.compile(
    r"união europeia|\bUE\b|\bue\b|comissão europeia|parlamento europeu|europa\b|europeu|"
    r"europol|enisa|estados unidos|\beua\b|americano|norte-americano|china|chinês|"
    r"chineses|rússia|russo|ucrânia|ucraniano|israel|israelita|irão|iraniano|iraque|"
    r"coreia|norte-coreano|índia|indiano|japão|japonês|brasil|brasileiro|reino unido|"
    r"britânico|inglaterra|frança|francês|alemanha|alemão|espanha|espanhol|itália|italiano|"
    r"holanda|neerland|polónia|polaco|grécia|grego|austrália|australian|canadá|canadian|"
    r"méxico|argentina|chile\b|colômbia|bélgica|suíça|suíço|áustria|suécia|noruega|"
    r"dinamarca|finlândia|irlanda|escócia|turquia|hungria|roménia|bulgária|sérvia|croácia|"
    r"eslováquia|chéquia|lituânia|letónia|estónia|luxemburgo|taiwan|hong kong|singapura|"
    r"vietname|tailândia|paquistão|arábia|emirados|indonésia|filipinas|nigéria|"
    r"áfrica do sul|egito|angola|moçambique|\bcisa\b|\bfbi\b|\bnsa\b|interpol|nato\b|otan",
    re.I)
NOISE = re.compile(
    r"vai marcar o dia|o que marca|\bagenda\b|para que serve|webinar|conferência|workshop|"
    r"cursos? (de|gratuit)|\bformação\b|candidaturas|prémio|como se proteger|\bdicas\b|"
    r"\bguia\b|falso ataque|simulacro|simulação|exercício (de|para)|"
    r"inquérito|estudo|barómetro|sondagem|quase metade|metade das|"
    r"\b(crescem|aumentam|aumentaram|aumentou|disparam|dispararam|disparar|subiram|subiu)\b|"
    r"ciberataques? em portugal (crescem|aumentam)|tendências?|previsões|o que é\b|"
    r"como funciona|especialistas explicam", re.I)
# Sites de tecnologia/segurança: cobrem muito incidente global, por isso aqui o
# sinal português forte é obrigatório.
TECH_SRC = re.compile(r"^(Tek Notícias|Pplware|IT Security|itsecurity\.pt|TugaTech|SAPO)$", re.I)


# Só fontes aceites: imprensa/televisão nacionais com redação própria e três
# sites de tecnologia/segurança. Lista curada por mim, sujeita a veto do Miguel.
ALLOW_SRC = re.compile(
    r"^(CNN Portugal|RTP|SIC( Notícias)?|TVI|Expresso|Público|Observador|"
    r"Diário de Notícias|Jornal de Notícias|ECO|Jornal de Negócios|"
    r"Jornal Económico|Dinheiro Vivo|SÁBADO|Renascença|TSF|Lusa|Visão|SAPO|"
    r"Tek Notícias|Pplware|IT Security|itsecurity\.pt|TugaTech)$", re.I)


HARD_FOREIGN = re.compile(r"brasil|brasileir|angolan|moçambican|espanhol|espanhola", re.I)


def keep_source(name):
    return bool(ALLOW_SRC.match((name or "").strip()))


def _norm(s):
    return re.sub(r"[\W_]+", "", (s or "").lower())


def _key(date, title):
    return (date, _norm(html.unescape(title)))


def _curadoria():
    """curadoria.json; estragado = parar (sem as exclusões voltava a publicar o retirado à mão)."""
    f = ROOT / "curadoria.json"
    return json.loads(f.read_text()) if f.exists() else {}


def _load_excl():
    j = _curadoria()
    return ({_key(d, t) for d, t in j.get("excluir", [])},
            {_key(d, t) for d, t in j.get("aprovar", [])})


def _load_tipos():
    """"tipo": listas [data, título, tipo] que fixam o tipo à mão."""
    return {_key(d, t): tp for d, t, tp in _curadoria().get("tipo", [])
            if tp in ("incidente", "alerta", "contexto")}


EXCL, APROV = _load_excl()  # curadoria manual: (data, título normalizado)
QUARENTENA = ROOT / "quarentena.json"
_quar_new = []  # itens ambíguos desta execução (sem sinal PT e ainda não revistos)


def excluded(date, title, source=None):
    return (date, _norm(clean_title(title, source))) in EXCL


def approved(date, title, source=None):
    return (date, _norm(clean_title(title, source))) in APROV


def clean_title(title, source):
    """O Google acrescenta ' - <fonte>' ao título; 'CNN Portugal' fazia
    qualquer título parecer português. Retira o sufixo antes de filtrar.
    Títulos do Arquivo.pt trazem '<fonte> | ' à frente ou ' | <secção>' atrás:
    fica o segmento mais longo (o título real)."""
    title = re.sub(r"</?(em|strong|b|i|span)\b[^>]*>", "", html.unescape(title or ""))   # marcação que alguns jornais põem no título
    suf = " - " + (source or "").strip()
    if len(suf) > 3 and title.endswith(suf):
        title = title[: -len(suf)].rstrip()
    if " | " in title:
        title = max(title.split(" | "), key=len).strip()
    return title


def keep_title(title, source=None):
    """Filtro por título (e fonte); usado na recolha e ao reavaliar registos antigos."""
    if "\ufffd" in title:   # codificação estragada na origem (ex.: RTP via Arquivo.pt)
        return False
    if NOISE.search(title):
        return False
    if source and TECH_SRC.match(source.strip()) and not has_pt(title):
        return False
    if FOREIGN.search(title) and not has_pt(title):
        return False
    # "Ministério da Saúde brasileiro" casa com 'ministério da' (sinal fraco):
    # nacionalidade estrangeira explícita sem 'Portugal/portugueses' no título = fora.
    if HARD_FOREIGN.search(title) and not re.search(r"portug|lisboa|\.pt\b", title, re.I):
        return False
    return True


def get(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def iso_day(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d")


_health = {}   # fonte -> {"ok": bool, "n": itens lidos}; gravado em data.json["fontes"]


def _h(name, ok, n=0):
    _health[name] = {"ok": bool(ok), "n": int(n)}


def make_event(title, link, day, src_name):
    """Aplica TODOS os filtros a um artigo (venha do Google ou de um feed direto).
    Devolve o evento, ou None (rejeitado, excluído ou enviado para a quarentena)."""
    if not (title and link and link.startswith("https://")):
        return None
    if not keep_source(src_name):
        return None
    title = re.sub(r"<!\[CDATA\[|\]\]>", "", title).strip()   # alguns feeds trazem o CDATA em duplicado
    title = clean_title(title, src_name)
    oficial.ver(title, link, day, src_name)   # números oficiais do CERT.PT, fora dos filtros de incidentes
    if not KW.search(title) or not keep_title(title, src_name):
        return None
    if excluded(day, title, src_name):
        return None
    # Só entra sem revisão quem tiver sinal português explícito ou já aprovado;
    # o resto vai para quarentena (revisão manual) em vez de aparecer na página.
    if not (has_pt(title) or approved(day, title, src_name)):
        _quar_new.append({"date": day, "title": title, "source": src_name, "url": link})
        return None
    return {"date": day, "kind": "noticia", "title": title, "source": src_name, "url": link}


def _parse_xml(raw):
    # Mitigação XXE/billion-laughs sem dependências: um RSS legítimo
    # não declara DOCTYPE nem entidades; rejeitar se aparecerem.
    if re.search(rb"<!\s*(DOCTYPE|ENTITY)", raw, re.I):
        raise ValueError("XML com DOCTYPE/ENTITY rejeitado")
    end = raw.rfind(b"</rss>")  # alguns feeds (CNN) trazem lixo depois do fecho
    if end != -1:
        raw = raw[:end + 6]
    return ET.fromstring(raw)


def news_events(q):
    """Notícias do Google Notícias RSS para uma pesquisa; None se falhar."""
    url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(q) +
           "&hl=pt-PT&gl=PT&ceid=PT:pt-150")
    try:
        root = _parse_xml(get(url))
    except Exception as e:  # uma fonte em baixo não deve parar as outras
        print(f"aviso: RSS '{q[:60]}' falhou: {e}", file=sys.stderr)
        return None
    events = []
    for it in root.iter("item"):
        pub = it.findtext("pubDate")
        src = it.find("source")
        src_name = (src.text if src is not None else "") or ""
        if not pub:
            continue
        try:
            day = iso_day(parsedate_to_datetime(pub))
        except (ValueError, TypeError, OverflowError):
            continue
        ev = make_event(it.findtext("title") or "", (it.findtext("link") or "").strip(),
                        day, src_name)
        if ev:
            events.append(ev)
    return events


# Feeds RSS diretos dos jornais aceites (só o recente; todos os temas, filtrados aqui).
# Testados em 23 dez 2026. Fora por recusarem/não terem feed: Expresso, SIC Notícias,
# DN, JN, Público, Renascença, Visão, TugaTech.
FEEDS = [
    ("Observador", "https://observador.pt/feed/"),
    ("ECO", "https://eco.sapo.pt/feed/"),
    ("CNN Portugal", "https://cnnportugal.iol.pt/rss"),
    ("RTP", "https://www.rtp.pt/noticias/rss"),
    ("Jornal de Negócios", "https://www.jornaldenegocios.pt/rss"),
    ("SÁBADO", "https://www.sabado.pt/rss"),
    ("Tek Notícias", "https://tek.sapo.pt/rss"),
    ("Pplware", "https://pplware.sapo.pt/feed/"),
]


def fetch_all(sources, timeout=30):
    """Descarrega várias fontes em paralelo (um pedido por site); devolve (nome, bytes|None)
    pela ordem dada, para o resultado não depender de quem responde primeiro."""
    def um(src):
        try:
            return src[0], get(src[1], timeout=timeout)
        except Exception as e:
            print(f"aviso: {src[0]} falhou: {e}", file=sys.stderr)
            return src[0], None
    with ThreadPoolExecutor(len(sources)) as ex:
        return list(ex.map(um, sources))


def feed_events(name, raw):
    try:
        root = _parse_xml(raw)
    except Exception as e:
        print(f"aviso: feed {name} falhou: {e}", file=sys.stderr)
        _h(name, False)
        return None
    out = []
    _h(name, True, len(list(root.iter("item"))))
    for it in root.iter("item"):
        pub = it.findtext("pubDate")
        try:
            day = iso_day(parsedate_to_datetime(pub))
        except Exception:
            continue
        ev = make_event(it.findtext("title") or "", (it.findtext("link") or "").strip(), day, name)
        if ev:
            out.append(ev)
    return out


# Sitemaps de notícias (padrão Google News), anunciados no robots.txt de cada jornal:
# título, data e endereço dos artigos recentes. Testados em 23 dez 2026.
SITEMAPS = [
    ("Diário de Notícias", "https://www.dn.pt/news_sitemap.xml"),
    ("Jornal de Notícias", "https://www.jn.pt/feed/news/sitemap.xml"),
    ("TSF", "https://www.tsf.pt/feed/news/sitemap.xml"),
    ("Expresso", "https://expresso.pt/sitemap/news.xml"),
    ("SIC Notícias", "https://sicnoticias.pt/sitemap/news.xml"),
    ("Público", "https://www.publico.pt/sitemaps/news.xml"),
]
_NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9",
       "n": "http://www.google.com/schemas/sitemap-news/0.9"}


def sitemap_events(name, raw):
    try:
        root = _parse_xml(raw)
    except Exception as e:
        print(f"aviso: sitemap {name} falhou: {e}", file=sys.stderr)
        _h(name, False)
        return None
    urls = root.findall("s:url", _NS)
    _h(name, True, len(urls))
    out = []
    for u in urls:
        link = (u.findtext("s:loc", "", _NS) or "").strip()
        title = u.findtext("n:news/n:title", "", _NS) or ""
        pub = u.findtext("n:news/n:publication_date", "", _NS) or ""
        day = pub[:10]
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            continue
        ev = make_event(title, link, day, name)
        if ev:
            out.append(ev)
    return out


def _from(sources, parse, timeout):
    events = []
    for name, raw in fetch_all(sources, timeout):
        if raw is None:
            _h(name, False)
        else:
            events += parse(name, raw) or []
    return events


def from_feeds():
    return _from(FEEDS, feed_events, 30)


def from_sitemaps():
    return _from(SITEMAPS, sitemap_events, 40)


def from_news():
    events, falhas = [], 0
    for q in QUERIES:
        r = news_events(q)
        if r is None:
            falhas += 1
        events += r or []
        time.sleep(1)
    _h("Google Notícias", falhas <= len(QUERIES) // 2, len(QUERIES) - falhas)
    return events


def _rw_key():
    """Chave da API PRO do ransomware.live: variável de ambiente (Action) ou ficheiro local."""
    k = os.environ.get("RWLIVE_KEY", "").strip()
    if not k:
        try:
            k = (Path.home() / ".config/cyber-calendar/rwlive_key").read_text().strip()
        except Exception:
            k = ""
    return k


def _rw_fetch():
    """Lista de vítimas PT. PRO (60 pedidos/min) se houver chave; senão, ou se falhar,
    a API gratuita (1 pedido/min). Devolve None se tudo falhar."""
    key = _rw_key()
    if key:
        try:
            req = urllib.request.Request(
                "https://api-pro.ransomware.live/victims/?country=PT",
                headers={**UA, "X-API-KEY": key})
            with urllib.request.urlopen(req, timeout=40) as r:
                j = json.loads(r.read())
            if isinstance(j, dict) and isinstance(j.get("victims"), list):
                return j["victims"]
            print("aviso: resposta inesperada da API PRO; a usar a gratuita", file=sys.stderr)
        except Exception as e:  # nunca imprimir a chave nem o pedido
            print(f"aviso: API PRO do ransomware.live falhou ({type(e).__name__}); a usar a gratuita",
                  file=sys.stderr)
    for attempt in (1, 2):  # gratuita: limite de 1 pedido/minuto
        try:
            data = json.loads(get("https://api.ransomware.live/v2/countryvictims/PT"))
            break
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt == 1:
                time.sleep(65)
                continue
            print(f"aviso: ransomware.live falhou: {e}", file=sys.stderr)
            return None
        except Exception as e:
            print(f"aviso: ransomware.live falhou: {e}", file=sys.stderr)
            return None
    if not isinstance(data, list):  # ex.: {"message": "1 per 1 minute"}
        print(f"aviso: resposta inesperada de ransomware.live: {str(data)[:80]}", file=sys.stderr)
        return None
    return data


_SETORES = {
    "Manufacturing": "Indústria", "Technology": "Tecnologia",
    "Professional Services": "Serviços profissionais",
    "Agriculture and Food Production": "Agricultura e alimentação",
    "Hospitality": "Hotelaria e restauração", "Government & Defense": "Estado e defesa",
    "Transportation": "Transportes", "Financial Services": "Serviços financeiros",
    "Healthcare": "Saúde", "Energy & Utilities": "Energia e serviços essenciais",
    "Retail & E-Commerce": "Comércio", "Education": "Educação", "Other": "Outro",
}


def from_ransomware():
    data = _rw_fetch()
    _h("ransomware.live", data is not None, len(data or []))
    if data is None:
        return []
    events = []
    for v in data:
        # attackdate = data estimada do ataque/publicação; discovered = quando o site a viu
        d = (v.get("attackdate") or v.get("discovered") or "")[:10]
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) or d < "2016-01-01":
            continue
        # só a categoria de uma lista fechada: a descrição traz nomes, NIF e contactos da vítima
        sector = _SETORES.get(v.get("activity"), "setor n/d")
        grupo = str(v.get("group") or v.get("group_name") or "?")[:40]
        events.append({
            "date": d,
            "kind": "ransomware",
            # sem nome da vítima: alegação de criminosos, por verificar
            "title": f"Alegada vítima de ransomware ({'setor: ' + sector if sector != 'setor n/d' else sector}) reivindicada por {grupo}",
            "source": "ransomware.live",
            "url": "https://www.ransomware.live/",
            # o id da API é o nome da vítima em base64: guardar só um resumo, para distinguir registos
            "rid": hashlib.sha256(str(v.get("id") or "").encode()).hexdigest()[:16],
        })
    return events


_STOP = set("""a o as os um uma uns umas de do da dos das em no na nos nas por para com sem sob
sobre entre apos ate que se ao aos como mais menos muito ja nao sim foi ser sao esta estao ha
tem teve vai vao pode podem diz dizem segundo apos ainda novo nova mesmo mesma outro outra""".split())
_GENERIC = set("""ciberataque ciberataques ataque ataques informatico informaticos informatica alvo vitima
vitimas hackers hacker dados fuga roubo roubados expostos expoe expor clientes cliente sistemas
sistema servicos servico site sites portal plataforma empresa empresas grupo banco bancos
portugal portugues portuguesa portugueses governo estado ministerio entidade entidades confirma
confirmou afeta afetou sofre sofreu detalhes saber sabe ponto situacao fica ficam apos contra
hospital universidade camara municipal junta instituto autoridade centro nacional ransomware
phishing malware cibersegurança ciberseguranca incidente incidentes seguranca digital digitais
acesso acedido acederam acedeu nome pessoais pessoal utilizadores utentes cidadaos pagamentos
contas conta ligacao suspende suspensos suspenso restabelecido retoma disponivel indisponivel
alerta alertas esquema campanha burla burlas golpe golpes mensagens falsas falso falsa""".split())
_ALIAS = {"caixa": "cgd", "millennium": "bcp", "protecção": "protecao", "proteccao": "protecao"}


def _strip(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _sig(title):
    """(tokens distintivos, entidades) de um título, para agrupar o mesmo incidente.
    A 1.ª palavra só conta como entidade se for sigla ou vier seguida de outra maiúscula
    ('Caixa Geral...'), porque todas as frases começam por maiúscula."""
    dist, ents = set(), set()
    ws = re.findall(r"[A-Za-zÀ-ÿ]+", title)
    for i, w in enumerate(ws):
        if len(w) < 3:
            continue
        t = _ALIAS.get(_strip(w).lower(), _strip(w).lower())
        if t in _STOP or t in _GENERIC or (len(t) < 4 and t not in ("cgd", "bcp", "sns", "ama", "imt")):
            continue
        dist.add(t)
        is_ent = w.isupper() and len(w) >= 3
        if not is_ent and w[0].isupper():
            is_ent = i > 0 or (len(ws) > 1 and ws[1][:1].isupper())
        if is_ent:
            ents.add(t)
    return dist, ents


_DE_NOVO = re.compile(r"\bsegundo (em|ataque|ciber)|volta a ser alvo|novamente alvo|de novo alvo", re.I)


def assign_groups(events, window_days=3, gap_days=21):
    """Junta as notícias do mesmo caso e acrescenta:
      tp  tipo do artigo (incidente | alerta | contexto), ver classificar.py
      ent entidade atingida ("" se não identificada)
      g   id do grupo; gd data do primeiro artigo.
    Com entidade: mesma entidade, sem pausas maiores que gap_days. Sem entidade: pelo menos
    2 palavras distintivas em comum em window_days. Nunca junta tipos diferentes.
    Ransomware: um grupo por registo."""
    day = lambda s: datetime.strptime(s, "%Y-%m-%d").toordinal()
    news = sorted((e for e in events if e["kind"] == "noticia"), key=lambda e: (e["date"], e["title"]))
    grupos, abertos, soltos = [], {}, []
    tipos = _load_tipos()
    for e in news:
        e["tp"] = tipos.get((e["date"], _norm(e["title"]))) or classificar.tipo(e["title"], e["date"])
        e["ent"] = classificar.entidade(e["title"], e["date"]) if e["tp"] == "incidente" else ""
        o = day(e["date"])
        if e["ent"]:
            g = abertos.get(e["ent"])
            novo = bool(_DE_NOVO.search(e["title"]))
            if g and o - g["fim"] <= gap_days and not (novo and not g["novo"] and o - g["ini"] >= 2):
                g["ms"].append(e)
                g["fim"], g["novo"] = o, g["novo"] or novo
            else:
                g = {"ms": [e], "ini": o, "fim": o, "novo": novo}
                abertos[e["ent"]] = g
                grupos.append(g)
            continue
        sig = _sig(e["title"])[0]
        for g in reversed(soltos):
            if o - g["fim"] > window_days:
                continue
            if g["tp"] == e["tp"] and any(len(sig & s) >= 2 or _norm(e["title"]) == n for s, n in g["sigs"]):
                break
        else:
            g = {"ms": [], "tp": e["tp"], "sigs": []}
            soltos.append(g)
            grupos.append(g)
        g["ms"].append(e)
        g["fim"] = o
        g["sigs"].append((sig, _norm(e["title"])))
    for g in grupos:
        first = g["ms"][0]
        gid = hashlib.md5((first["date"] + first["title"]).encode()).hexdigest()[:8]
        for e in g["ms"]:
            e["g"], e["gd"] = gid, first["date"]
    for e in events:
        if e["kind"] != "noticia":
            e["g"] = hashlib.md5((e["date"] + e["title"] + e["kind"] + str(e.get("rid", ""))).encode()).hexdigest()[:8]
            e["gd"] = e["date"]
    return events


def juntar(events):
    """Casos que o agrupamento automático parte: curadoria.json "juntar" = listas de [data, título]."""
    for lista in _curadoria().get("juntar", []):
        chaves = {_key(d, t) for d, t in lista}
        gs = {e["g"] for e in events if (e["date"], _norm(e["title"])) in chaves}
        if len(gs) < 2:
            continue
        todos = [e for e in events if e["g"] in gs]
        primeiro = min(todos, key=lambda e: (e["gd"], e["g"]))
        g, gd = primeiro["g"], primeiro["gd"]
        for e in todos:
            e["g"], e["gd"] = g, gd
    return events


def merge_save(new):
    old, prev_data_quar, prev_fontes = [], [], {}
    if OUT.exists():
        # ilegível = parar: continuar com a lista vazia apagava o histórico
        _j = json.loads(OUT.read_text())
        old, prev_data_quar = _j["events"], _j.get("quarentena", [])
        prev_fontes = _j.get("fontes", {})
    # A API devolve sempre a lista completa de Portugal: substituir as alegações antigas
    # evita duplicados quando a data muda (attackdate vs discovered). Salvaguarda: só se a
    # lista nova tiver pelo menos 80% das antigas.
    _new_rw = [e for e in new if e.get("kind") == "ransomware"]
    _old_rw = [e for e in old if e.get("kind") == "ransomware"]
    if _new_rw and len(_new_rw) >= 0.8 * len(_old_rw):
        old = [e for e in old if e.get("kind") != "ransomware"]
    seen, merged = set(), []
    # normaliza e reavalia notícias já guardadas com o filtro atual
    old = [dict(e, title=clean_title(re.sub(r"<!\[CDATA\[|\]\]>", "", e["title"]).strip(), e.get("source")))
           if e.get("kind") == "noticia" else e for e in old]
    kept_old = []
    for e in old:
        if e.get("kind") != "noticia":
            kept_old.append(e)
            continue
        if excluded(e["date"], e["title"], e.get("source")):
            continue
        # o que um filtro novo rejeitar vai para quarentena (revisão), não desaparece
        if not approved(e["date"], e["title"], e.get("source")) and not (
                keep_title(e["title"], e.get("source")) and keep_source(e.get("source"))
                and has_pt(e["title"])):
            _quar_new.append({k: e[k] for k in ("date", "title", "source", "url")})
            continue
        kept_old.append(e)
    for e in kept_old + new:
        key = (e["date"], e["kind"], _norm(e["title"]) if e["kind"] == "noticia" else (e.get("rid") or e["title"]))
        if key in seen:
            continue
        seen.add(key)
        merged.append({k: v for k, v in e.items() if k not in ("g", "gd", "tp", "ent")})
    merged = [e for e in merged if e["date"] >= "2016-01-01"]  # fora do intervalo do projeto
    juntar(assign_groups(merged))
    merged.sort(key=lambda e: (e["date"], e["kind"], e["title"]), reverse=True)
    OUT.parent.mkdir(exist_ok=True)
    quar = save_quarantine(prev_data_quar)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    fontes = dict(prev_fontes)   # scripts de histórico não passam por aqui com saúde: mantém o anterior
    for nome, h in _health.items():
        ult = now if h["ok"] else (prev_fontes.get(nome, {}).get("ultimo_ok") or "")
        fontes[nome] = {"ok": h["ok"], "n": h["n"], "ultimo_ok": ult}
    tmp = OUT.with_suffix(".tmp")   # escrever à parte e trocar: nunca deixa o ficheiro a meio
    tmp.write_text(json.dumps({
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "events": merged,
        "quarentena": quar,   # persiste entre execuções da Action (só data.json é publicado)
        "fontes": fontes,     # saúde de cada fonte na última recolha
    }, ensure_ascii=False, indent=1))
    tmp.replace(OUT)
    n_groups = len({e["g"] for e in merged})
    print(f"{len(new)} recolhidos agora, {len(merged)} registos em {n_groups} ocorrências "
          f"-> {OUT} | quarentena: {len(_quar_new)} novos")


def save_quarantine(prev=()):
    cur = list(prev)
    if QUARENTENA.exists():
        try:
            cur += json.loads(QUARENTENA.read_text()).get("itens", [])
        except Exception:
            pass
    seen, out = set(), []
    for it in cur + _quar_new:
        it = dict(it, title=clean_title(it["title"], it.get("source")).strip())
        k = (it["date"], _norm(it["title"]))
        if k in seen or k in EXCL or k in APROV:   # já decidido
            continue
        seen.add(k)
        out.append(it)
    out.sort(key=lambda i: i["date"], reverse=True)
    out = [i for i in out if i["date"] >= "2016-01-01"]
    QUARENTENA.write_text(json.dumps(
        {"_nota": "Títulos sem sinal português explícito, à espera de revisão manual. "
                  "Aprovar/excluir em curadoria.json.", "itens": out}, ensure_ascii=False, indent=1))
    return out


def main():
    merge_save(from_news() + from_feeds() + from_sitemaps() + from_ransomware())
    try:
        oficial.correr(get)
    except Exception as e:
        print("aviso: números oficiais falharam:", e, file=sys.stderr)


if __name__ == "__main__":
    main()
