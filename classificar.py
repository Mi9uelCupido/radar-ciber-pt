"""Classificação de títulos: tipo de artigo e entidade atingida. Só regras, sem rede.

tipo(titulo) devolve:
  "incidente"  fala de um incidente concreto (primeira notícia ou acompanhamento)
  "alerta"     campanhas de phishing/burla/malware sem entidade invadida
  "contexto"   estatísticas, opinião, prevenção, detenções, desmentidos
entidade(titulo) devolve o nome canónico da entidade atingida, ou "" se não souber.
Só "incidente" conta como ocorrência na página.
"""
import re
import unicodedata


def plano(s):
    s = "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s.lower().replace("\u200b", "")).strip()


# (nome canónico, expressão sobre o título sem acentos e em minúsculas).
# A ordem conta: em títulos com várias entidades ganha a que aparece primeiro no TÍTULO;
# a ordem da lista só desempata.
_ENT = [(n, re.compile(p)) for n, p in [
    ("CGD", r"\bcgd\b|caixa geral|\bcaixadirecta\b|\ba caixa\b|\bda caixa\b|^caixa (foi )?alvo"),
    ("BCP", r"\bbcp\b|millennium"),
    ("Novo Banco", r"novo ?banco"),
    ("Banco de Portugal", r"banco de portugal"),
    ("Montepio", r"\bmontepio\b"),
    ("Vodafone", r"\bvodafone\b|\bvodadone\b"),
    ("Altice/MEO", r"\baltice\b|\bmeo\b|portugal telecom|^pt[: ]|\ba pt\b"),
    ("NOS", r"\bda nos\b|\ba nos\b"),
    ("EDP", r"\bedp\b|\bmexia\b"),
    ("Galp", r"\bgalp\b"),
    ("REN", r"\bda ren\b"),
    ("TAP", r"\btap\b"),
    ("CTT", r"\bctt\b"),
    ("Impresa", r"\bimpresa\b|(sites?|dona|grupo) d[ao] (expresso|sic)\b|expresso e (da )?sic\b|sic e (do )?expresso|a sic/expresso|sites . ?do .expresso|expresso. e sic|diretor do expresso|expresso tem novo site"),
    ("Trust in News", r"trust in news|dona da visao|detentora da .?visao|(grupo da )?revista .?visao"),
    ("Cofina", r"\bcofina\b"),
    ("Lusa", r"\blusa\b"),
    ("Global Media", r"global media|jornal de noticias.{0,25}tsf|\bjn\b.{0,20}\btsf\b"),
    ("Sonae", r"\bsonae\b|\bdo continente\b|continente online|(supermercados?|hipermercados?) continente"),
    ("Germano de Sousa", r"germano d"),
    ("Segurança Social", r"seguranca social"),
    ("Autoridade Tributária", r"autoridade tributaria|portal das financas"),
    ("Parlamento", r"\bparlamento\b|assembleia da republica"),
    ("SEF", r"\bsef\b"),
    ("AMA", r"\bama\b|\bgov\.pt|(servicos|plataformas|entidades) (e servicos )?(do estado|publicas)|ciberataque aos servicos publicos|ciberataque ao estado portugues|agencia para a modernizacao|autenticacao\.gov|chave movel"),
    ("EMGFA/Defesa", r"\bemgfa\b|estado-maior|forcas armadas|minist(erio|ra) da defesa|n?a defesa\b|\bcemgfa\b|ministro da defesa|nuno melo|(documentos?|dados) .{0,20}\bnato\b"),
    ("Ministério da Justiça", r"ministerio da justica|a justica\b|\bcitius\b"),
    ("Ministério da Economia", r"ministerio da economia"),
    ("Ministério da Educação", r"ministerio da educacao"),
    ("Ministério Público", r"procuradoria|\bpgr\b|ministerio publico (sofreu|foi alvo|tera sido)|ataque informatico ao ministerio publico"),
    ("Saúde da Madeira", r"\bsesaram\b|(saude|hospital|servico regional).{0,30}(madeira|funchal)|madeira.{0,40}(medicos|servicos partilhados)|(ataque|atividade clinica).{0,40}madeira"),
    ("Hospital Garcia de Orta", r"garcia de h?orta|hospital .{0,12}almada"),
    ("Hospital do Litoral Alentejo", r"litoral alentej|santiago do cacem"),
    ("Hospital de Ponta Delgada", r"ponta delgada|hospital.{0,20}acores"),
    ("Eletricidade dos Açores", r"eletricidade dos acores|\beda\b"),
    ("Águas de Portugal", r"aguas de portugal"),
    ("Águas do Porto", r"aguas (e energia )?do porto"),
    ("Coindu", r"\bcoindu\b"),
    ("Conforama", r"\bconforama\b"),
    ("PLMJ", r"\bplmj\b"),
    ("Sporting", r"\bsporting\b"),
    ("Benfica", r"\bbenfica\b"),
    ("Chega", r"\bchega (diz|alvo|foi|queixa|denuncia)|(site|portal) do chega"),
    ("GNR", r"dados da gnr"),
    ("Câmara da Feira", r"camara (municipal )?(da|de santa maria da) feira"),
    ("Câmara do Porto", r"camara (municipal )?do porto"),
    ("PSP", r"seguranca privada da psp"),
    ('Endesa', r"\bendesa\b"),
    ('GoFit', r"\bgofit\b"),
    ('Dominios.pt', r"dominios\.pt"),
    ('IKEA', r"\bikea\b"),
    ('Brico Depôt', r"brico depot"),
    ('Fuga de 11 milhões de registos', r"11 milhoes de (portugueses|registos)"),
    ('Proteção Civil dos Açores', r"protec?cao civil dos acores"),
    ('Base de dados dos bombeiros', r"dos bombeiros|bombeiros (portugueses|de todo)|aos bombeiros"),
    ('Santa Casa (Jogos)', r"jogos (da )?santa casa|santa casa.{0,40}(portal|jogos)"),
    ('BAI Europa', r"bai europa"),
    ('Libax', r"\blibax\b"),
    ('EPAL', r"\bepal\b"),
    ('ADENE', r"\badene\b|certificacao energetica"),
    ('IMT', r"\bimt\b"),
    ('ASAE', r"\basae\b"),
    ('Worten', r"\bworten\b"),
    ('Intermarché', r"intermarche"),
    ('SMAS de Sintra', r"smas de sintra"),
    ('SIRP/Secretas', r"\bsirp\b|servicos secretos|as secretas portuguesas|das secretas portuguesas"),
    ('CIM Região de Leiria', r"intermunicipal da regiao de leiria"),
    ('Metro Mondego', r"metro mondego"),
    ('CCDR Algarve', r"ccdr algarve"),
    ('Misericórdia de Santo Tirso', r"misericordia de santo tirso"),
    ('Locky', r"\blocky\b"),
    ('Navigator', r"\bnavigator\b"),
    ('Santa Madalena', r"santa madalena"),
    ('Louis Vuitton', r"louis vuitton"),
    ('Conselho Superior da Magistratura', r"superior da magistratura"),
    ('Generali Tranquilidade', r"\btranquilidade\b"),
    ('Fidelidade', r"^fidelidade\b"),
    ('Salesianos', r"salesianos"),
    ('Navegante/TML', r"\bnavegante\b|\btml\b|passes? de transporte"),
    ('Ministério da Saúde', r"ministerio da saude|\bspms\b"),
    ('SNS', r"ataque informatico (ao )?sns"),
    ('Sport Zone', r"sport zone"),
    ('Fafe', r"\bfafe\b"),
    ('Notários', r"\bnotarios\b"),
    ('Petições', r"site portugues de peticoes"),
    ('Luís Simões', r"luis simoes"),
    ('Sindicato da PSP', r"sindicato da psp"),
    ('Visabeira', r"visabeira"),
    ('Super Bock', r"super bock"),
    ('DGS', r"dire[c]?cao-geral da saude|^dgs\b"),
    ('Porto de Lisboa', r"porto de lisboa"),
    ('INEM', r"\binem\b"),
    ('WhatsApp', r"whatsapp"),
    ('Transtejo/Soflusa', r"transtejo"),
    ('FC Porto', r"fc porto"),
    ('Jornal i/Nascer do Sol', r"jornal .?i\b|nascer do sol|jornal inevitavel"),
    ('Amnistia Internacional', r"amnistia"),
    ('Egor', r"recrutamento egor"),
    ('Governo e PSD Madeira (Facebook)', r"psd ?/? ?madeira|facebook do governo"),
    ('Carris', r"\bcarris\b"),
    ('Transportes de Coimbra', r"transportes de coimbra"),
    ('Ordem dos Engenheiros', r"ordem dos engenheiros"),
    ('Jornal Económico', r"^(ciberataques: )?jornal economico"),
    ('PCP', r"\bpcp\b"),
    ('MNE', r"\bmne\b|negocios estrangeiros"),
    ('CUF', r"hospitais da cuf|\bcuf admite"),
    ('Olhares', r"\bolhares\b"),
    ('Inapa', r"\binapa\b"),
    ('Vieira de Almeida', r"vieira de almeida"),
    ('Portal das Matrículas', r"portal das matriculas"),
    ('Estoril-Sol', r"estoril-sol"),
    ('Força Aérea', r"forca aerea"),
    ('Associação de Árbitros', r"associacao (portuguesa )?de arbitros|\bapaf\b"),
    ('Primavera Software', r"primavera software"),
    ('Prosegur', r"\bprosegur\b"),
    ('Edenred', r"\bedenred\b|cartoes de refeicao"),
    ('Portal do Governo da Madeira', r"portal do governo regional da madeira"),
    ('Fundação Champalimaud', r"champalimaud"),
    ('Maçonaria', r"\bmaconaria\b"),
    ('DeBorla', r"deborla"),
    ('Andante', r"\bandante\b"),
    ('Lusitânia', r"^lusitania\b"),
    ('Junta de São Salvador', r"sao salvador"),
    ('Boom Festival', r"boom festival"),
    ('INE', r"\bine\b"),
    ('Cristina Ferreira', r"cristina ferreira"),
    ('Empresa do enxofre (Setúbal)', r"enxofre|nuvem toxica"),
    ('Windoh', r"\bwindoh\b"),
    ('Canvas', r"plataforma canvas"),
    ('Facebook (dados)', r"violacao de dados no facebook"),
    ('PJ/tribunais (IGFEJ)', r"instituto que gere o sistema informatico dos tribunais"),
]]

# Entidades com nome próprio variável: "Câmara de X", "Hospital de X"...
_NOME = r"((?:[A-ZÀ-Ý][\wÀ-ÿ'-]+)(?:\s+(?:(?:de|do|da|dos|das|e)\s+)?[A-ZÀ-Ý][\wÀ-ÿ'-]+){0,3})"
_GEN = [(rot, re.compile(p + _NOME)) for rot, p in [
    ("Câmara de ", r"\b(?:[Cc]âmara(?: [Mm]unicipal)?|[Mm]unic[ií]pio|[Aa]utarquia) (?:de|do|da|dos|das) "),
    ("Hospital ", r"\b[Hh]ospital (?:(?:de|do|da|dos|das) )?"),
    ("Universidade ", r"\b[Uu]niversidade (?:(?:de|do|da|dos|das) )?"),
    ("Politécnico de ", r"\b[Pp]olit[ée]cnico (?:de|do|da) "),
]]


# Casos conhecidos em que muitos títulos não dizem quem foi atingido: (início, fim, expressão, nome).
_CASOS = [(a, b, re.compile(r), n) for a, b, r, n in [
    ("2017-05-12", "2017-05-17", r"^(?!.*ministerio publico)", "WannaCry (ataque mundial)"),
    ("2017-06-27", "2017-06-29", r"", "NotPetya (ataque mundial)"),
    ("2017-12-20", "2017-12-22", r"", "Lista de credenciais (dez. 2017)"),
    ("2022-09-23", "2022-09-23", r"costa e marcelo", "TAP"),
    ("2023-08-06", "2023-08-12", r"hospitais|medicos|urgencias|utentes", "Saúde da Madeira"),
]]


def entidade(titulo, dia=""):
    achados = []
    p = plano(titulo)
    for a, b, rx, nome in _CASOS:
        if a <= dia <= b and rx.search(p):
            return nome
    for i, (nome, rx) in enumerate(_ENT):
        m = rx.search(p)
        if m:
            achados.append((m.start(), i, nome))
    for rot, rx in _GEN:
        m = rx.search(titulo or "")
        if m:
            achados.append((m.start(), len(_ENT), rot + m.group(1)))
    if achados:
        return min(achados)[2]
    # Entidade que não está na lista: "X alvo de ciberataque", "ciberataque à X".
    t = re.sub(r"^\s*(?:\d+h\s+|[\w-]+[.:] )", "", titulo or "")
    for rx in _NOVA:
        m = rx.search(t)
        if m and plano(m.group(1)).split()[0] not in _NAO_ENT:
            return m.group(1).strip()
    return ""


_ATQ = r"(?:[Cc]iber-?ataque|[Aa]taque (?:informático|hacker|de ransomware)|[Ff]uga de dados)"
_NOVA = [
    re.compile(r"^(?:[OA]s? )?(?:[Ss]ite d[aeo] |[Ee]mpresa |[Gg]rupo |[Tt]ecnológica |[Cc]línica )?" + _NOME +
               r"(?: Portugal)?,? (?:confirma |admite )?(?:foi |é |está a ser |terá sido |que foi )?(?:novamente )?(?:alvo|vítima|sofre\w*)\b"),
    re.compile(_ATQ + r"s? (?:à|ao|às|aos|na|no|nas|nos|contra [ao]s?) (?:empresa |grupo |site d[aeo] |rede )?" + _NOME),
]
_NAO_ENT = set("portugal portugueses estado governo empresas empresa hospitais bancos pais europa ue ucrania brasil espanha "
               "eua franca pj policia hackers ciberataque ataque dados site clientes ministerios autarquias escolas".split())


# --- tipo de artigo (sobre o texto sem acentos) ---
_ATAQUE = (r"ciber-?ataques?|ataques? informaticos?|ransomware|ataques? (de|dos) (hackers|piratas)|pirate?ad[oa]s?|"
           r"incidente de ciberseguranca|ataque malware|ataque a tap|fuga de dados|violacao de dados|dados (pessoais |de clientes )?(roubados|expostos)|roubo de|roubaram|hackers?|piratas? informatic")
# Entidade concreta a sofrer algo: prevalece sobre os sinais de contexto.
_VITIMA = re.compile(
    r"\b(alvos?|vitimas?) d[eoa]|sofre(u|ram)?\b|atacad[oa]s?\b|afetad[oa]s? por|"
    r"(ciber-?ataque|ataque informatico|ransomware|fuga de dados)s? (contra |na |no |nos |nas |ao |a |aos |as |da |do )|"
    r"apos (o |um )?(ciber-?ataque|ataque|incidente)|(por|devido a) (um )?ciber-?ataque|atingid[oa]s? por|ataque a tap|(para|confirma) .?incidente|(repoe|repost|restabelec|em baixo|indisponive)")
_ESTAT = re.compile(
    r"\bpor dia\b|por semana|por minuto|\bpor cento\b|\d ?%|triplica|duplica|"
    r"(aument|cresc|diminu|desc|sub)(a|e|em|am|ou|eu|eram|aram|ir|iu|iram|ido|ir)\b.{0,40}(ano|mes|semestre|trimestre|pandemia|portugal)|"
    r"a (aumentar|crescer|diminuir)|continu\w+ a (aumentar|crescer|diminuir)|mais afetad|paises mais|"
    r"\b\d[\d.]* (mil |milhoes )?(de )?(tentativas|ataques|incidentes|contas)|semestre|trimestre|ranking|relatorio anual|regist(a|ou) (menos|mais|pico)|soma \d|metade do ano|oitavo pais|identificou \d")
_CONTEXTO = re.compile(
    r"reportagem|opiniao|entrevista|podcast|debate|semanario|preparad[oa]s?\b.{0,30}ataque|como (evitar|saber|proteger)|"
    r"o que fazer|testes? de (stress|resistencia)|submete .{0,30}banco|seguros? (contra|de) ciber|investimento|"
    r"especialista|lei d|legislacao|estrategia|vaga de|onda de|paises\b|em todo o mundo|por todo o mundo|desment|nega (ter|ataque|que)|(descarta|afasta)\w* (possibilidade de )?(um )?ciber|(em|estado de|modo de) alerta|modo alerta|gabinete de crise|\bsis (alerta|diz)|avisa sis|alerta o sis|"
    r"risco|vulneraveis|preocupacao|receiam|prova de|prevencao|preventiv|maior ameaca|capacidade de resposta|preparacao|reforca|evitar (novos )?ciber|"
    r"condena|a questao nao e|para cada|ciber-?ataques em portugal\?|agencia da ue|ue acompanha|bruxelas|pro-russos|soberania|presidencia portuguesa|todos os dias|"
    r"exercicio|ensino a distancia|nao faz chamadas|passwords|criou condicoes|sob ataque de hackers estrangeiros|lesados|mapa de alvos|esconder ataques|exercito")
_TRIBUNAL = re.compile(
    r"\bdet(em|eve|iveram|id[oa]s?|encao|encoes)\b|\bapreende|tribunal eleitoral|desmantel|desfez rede|fecham servidor|perdido o rasto|julgamento(?!.*\bama\b)|\bjulgad|acusa(do|dos|r|cao)?\b.{0,40}(arguid|hacker|burla)|\barguid|condenad|"
    r"prisao|pena de|burlou|clonava|apanha .{0,40}(mulher|homen|suspeit)|rui pinto|extradi")
_ALERTA = re.compile(
    r"phishing|smishing|vishing|\bburlas?\b|fraudulent|mensagens? fals|emails? fals|\bfals[oa]s? (sms|email|mensag|site)|"
    r"\btrojan|novo malware|malware banc|campanha (de|maliciosa)|esquema|cuidado\b|tenha atencao|tome atencao")


def tipo(titulo, dia=""):
    p = plano(titulo)
    ataque = re.search(_ATAQUE, p)
    vitima = _VITIMA.search(p)
    ent = entidade(titulo, dia)
    if _TRIBUNAL.search(p):
        return "contexto"
    if _ALERTA.search(p) and not re.search(r"ciber-?ataque|ataque informatico|ransomware|fuga de dados", p):
        return "contexto" if _ESTAT.search(p) else "alerta"
    if _ESTAT.search(p) and not (ent and vitima and not re.search(r"\bpor dia\b|semestre|trimestre", p)):
        return "contexto"
    if _CONTEXTO.search(p) and not (ent and vitima and not re.search(r"desment|submete|reportagem|podcast|opiniao|cronologia|evitar (novos )?ciber|prevencao|preparad|reforca|para combater", p)):
        return "contexto"
    if ataque:
        # sem entidade nem sinal de vítima não dá para dizer que é um incidente concreto
        return "incidente" if ent or (vitima and not re.search(r"ciber-?ataques|ataques informaticos", p)) else "contexto"
    return "alerta" if _ALERTA.search(p) else "contexto"
