"""Do texto que a pessoa escreve aos trechos que o motor fala.

Marcas aceitas no meio do texto:
  [pausa]  [pausa 1,5]      silêncio, em segundos
  [voz: Nome]               troca de voz dali em diante
  [ritmo 0,9]               mais devagar (menor que 1) ou mais rápido dali em diante
"""
import re

from num2words import num2words as _n2w

from .base import Recusa

LIMITE = 230  # letras por trecho: acima disso o modelo começa a perder a entonação
JUNTAR = 60  # frases menores que isso se juntam com a seguinte
MARCA = re.compile(r"\[\s*(pausa|voz|ritmo)\s*:?\s*([^\]]*)\]", re.I)
ABREVIADAS = {"sr", "sra", "dr", "dra", "prof", "profa", "av", "etc", "ex", "obs", "pág", "nº", "tel", "art"}


def num2words(n, **k):
    return _n2w(n, **k).replace(",", "")


def _numero(t):
    return float(t.replace(".", "").replace(",", "."))


def _extenso(t):
    if "," in t:
        inteiro, casas = t.split(",")
        zeros = "zero " * (len(casas) - len(casas.lstrip("0")))
        resto = num2words(int(casas), lang="pt_BR") if int(casas) else ""
        return f"{num2words(int(inteiro.replace('.', '')), lang='pt_BR')} vírgula {zeros}{resto}".strip()
    return num2words(int(t.replace(".", "")), lang="pt_BR")


N = r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?"
ESCALA = r"mil|milhão|milhões|bilhão|bilhões|trilhão|trilhões"


def _dinheiro(m):
    valor, escala = m[1], m[2]
    if escala:
        return f"{_extenso(valor)} {escala}{' de' if escala.lower() != 'mil' else ''} reais"
    total = round(_numero(valor) * 100)
    reais, centavos = divmod(total, 100)
    partes = []
    if reais or not centavos:
        de = " de" if reais >= 1_000_000 and reais % 1_000_000 == 0 else ""
        partes.append(f"{num2words(reais, lang='pt_BR')}{de} {'real' if reais == 1 else 'reais'}")
    if centavos:
        partes.append(f"{num2words(centavos, lang='pt_BR')} {'centavo' if centavos == 1 else 'centavos'}")
    return " e ".join(partes)


def _hora(m):
    h, minutos = int(m[1]), int(m[2] or 0)
    if h > 23 or minutos > 59:
        return m[0]
    horas = {1: "uma", 2: "duas", 21: "vinte e uma", 22: "vinte e duas"}.get(h) or num2words(h, lang="pt_BR")
    return f"{horas} {'hora' if h < 2 else 'horas'}" + (f" e {num2words(minutos, lang='pt_BR')}" if minutos else "")


def por_extenso(t):
    """Números, dinheiro, porcentagem e hora em palavras. O que não reconhece fica como está."""
    t = re.sub(rf"R\$\s*({N})(?:\s+({ESCALA})\b)?", _dinheiro, t, flags=re.I)
    t = re.sub(rf"({N})\s*%", lambda m: f"{_extenso(m[1])} por cento", t)
    t = re.sub(r"\b(\d{1,2})h(\d{2})?\b", _hora, t)
    t = re.sub(r"\b(\d{1,2}):(\d{2})\b(?!:)", _hora, t)
    t = re.sub(r"\b(\d{1,3})([ºª])", lambda m: _ordinal(int(m[1]), m[2]), t)
    # Fica de fora o que está grudado em letra, barra, traço ou ponto: BIP39, 31/12, 1.0.2, telefone.
    return re.sub(rf"(?<![\w/.,:-])({N})(?![\w/:-]|[.,]\d)", lambda m: _extenso(m[1]), t)


def _ordinal(n, genero):
    o = num2words(n, lang="pt_BR", to="ordinal")
    return " ".join(re.sub("o$", "a", p) for p in o.split()) if genero == "ª" else o


def trocar(t, dicionario):
    """Aplica o dicionário de pronúncia: palavra inteira, sem ligar para maiúscula."""
    for par in dicionario:
        de, para = (par.get("de") or "").strip(), (par.get("para") or "").strip()
        if de and para:
            t = re.sub(rf"(?<!\w){re.escape(de)}(?!\w)", lambda _: para, t, flags=re.I)
    return t


def frases(t):
    """Corta em frases sem quebrar em abreviações nem em números."""
    saida, atual = [], ""
    for pedaco in re.split(r"(?<=[.!?…])(?=[\"”»')]*\s)", t):
        atual += pedaco
        fim = re.search(r"(\w+)\.$", atual.strip())
        if fim and (fim[1].lower() in ABREVIADAS or len(fim[1]) == 1 and fim[1].isupper()):
            continue
        # Aspas e parênteses que fecham pertencem à frase que acabou.
        m = re.match(r"[\"”»')]+", atual)
        if m and saida:
            saida[-1] += m[0]
            atual = atual[m.end():]
        if atual.strip():
            saida.append(atual.strip())
        atual = ""
    if atual.strip():
        saida.append(atual.strip())
    return saida


def _partir(f):
    """Frase comprida: corta na vírgula, no ponto e vírgula ou, sem saída, no espaço."""
    while len(f) > LIMITE:
        corte = max((m.end() for m in re.finditer(r"[,;:—–]\s", f[:LIMITE]) if m.end() > LIMITE // 3), default=0)
        corte = corte or f.rfind(" ", 0, LIMITE) + 1 or LIMITE
        yield f[:corte].strip()
        f = f[corte:].strip()
    if f:
        yield f


def e_pergunta(t):
    return t.rstrip("\"”»') ").endswith("?")


def _marca(m, estado):
    tipo, valor = m[1].lower(), m[2].strip()
    if tipo == "voz":
        if not valor:
            raise Recusa("Escreva o nome depois de [voz: ...].")
        estado["voz"] = valor
        return 0.0
    try:
        n = float(re.sub(r"\s*(s|seg|segundos?)$", "", valor, flags=re.I).replace(",", ".")) if valor else 1.0
    except ValueError:
        raise Recusa(f"Não entendi {m[0]}. Um exemplo: [{tipo} {'1,5' if tipo == 'pausa' else '0,9'}].") from None
    if tipo == "pausa":
        return min(max(n, 0.0), 30.0)
    estado["ritmo"] = min(max(n, 0.5), 2.0)
    return 0.0


def trechos(texto, pausa_frase=0.35, pausa_paragrafo=0.8, numeros=True, dicionario=()):
    """Lista de trechos: texto escrito, texto falado, pausa depois, voz e ritmo."""
    saida, estado = [], {"voz": None, "ritmo": 1.0}

    def por(t):
        falado = trocar(t, dicionario)
        falado = por_extenso(falado) if numeros else falado
        if re.search(r"\w", falado):
            saida.append({"texto": t, "falado": falado, "pergunta": e_pergunta(t), "pausa": pausa_frase, **estado})

    for paragrafo in re.split(r"\n\s*\n|\n", texto.replace("\r", "")):
        antes, inicio = len(saida), 0
        for m in [*MARCA.finditer(paragrafo), None]:
            pedaco = re.sub(r"\s+", " ", paragrafo[inicio : m.start() if m else None]).strip()
            junto = ""
            for f in frases(pedaco):
                # A pergunta fica sozinha: ela usa outra receita, que acerta a entonação do fim.
                if junto and (e_pergunta(f) or len(junto) >= JUNTAR or len(junto) + len(f) >= LIMITE):
                    por(junto)
                    junto = ""
                junto = f"{junto} {f}".strip()
                if e_pergunta(junto) or len(junto) > LIMITE:
                    for p in _partir(junto):
                        por(p)
                    junto = ""
            if junto:
                por(junto)
            if m:
                silencio = _marca(m, estado)
                if silencio and saida:
                    saida[-1]["pausa"] = silencio
                inicio = m.end()
        if len(saida) > antes and saida[-1]["pausa"] == pausa_frase:
            saida[-1]["pausa"] = pausa_paragrafo
    if not saida:
        raise Recusa("Escreva um texto para eu falar.")
    return saida
