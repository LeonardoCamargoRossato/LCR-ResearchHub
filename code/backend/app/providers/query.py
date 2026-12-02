"""Parse explicit Boolean expressions before translating provider syntax."""
import re
from dataclasses import dataclass

TOKEN = re.compile(r'"(?:[^"\\]|\\["\\])*"|[^\s()":]+|[():]')
FIELDS = {"title", "abstract", "keywords", "year"}
PRECEDENCE = {"OR": 1, "AND": 2, "NOT": 3}


@dataclass(frozen=True)
class Term:
    text: str
    phrase: bool = False
    field: str | None = None


@dataclass(frozen=True)
class Boolean:
    operator: str
    left: "Term | Boolean"
    right: "Term | Boolean | None" = None


def parse(expression):
    tokens = []
    end = 0
    for match in TOKEN.finditer(expression):
        if expression[end:match.start()].strip():
            raise ValueError("Expressão contém aspas ou escapes inválidos.")
        tokens.append(match.group())
        end = match.end()
    if expression[end:].strip() or not tokens or len(tokens) > 400:
        raise ValueError("Informe uma expressão válida com até 400 elementos.")
    tokens.reverse()

    def peek():
        return tokens[-1] if tokens else None

    def pop():
        if not tokens:
            raise ValueError("Equação incompleta.")
        return tokens.pop()

    def read(minimum=1):
        token = pop()
        if token == "(":
            node = read()
            if pop() != ")":
                raise ValueError("Agrupamento inválido.")
        elif token.upper() == "NOT":
            node = Boolean("NOT", read(3))
        else:
            field = None
            if peek() == ":":
                field = token.lower()
                pop()
                token = pop()
                if field not in FIELDS:
                    raise ValueError("Campo de busca desconhecido.")
            phrase = token.startswith('"')
            if token in {"(", ")", ":"} or token.upper() in PRECEDENCE or token == '""':
                raise ValueError("Termo inválido.")
            if field == "year" and not re.fullmatch(r"[0-9]{4}", token):
                raise ValueError("Use quatro algarismos no campo year.")
            node = Term(token, phrase, field)
        while peek() and peek().upper() in {"AND", "OR"} and PRECEDENCE[peek().upper()] >= minimum:
            operator = pop().upper()
            node = Boolean(operator, node, read(PRECEDENCE[operator] + 1))
        return node

    tree = read()
    if tokens:
        raise ValueError("Separe os termos com AND, OR ou AND NOT.")
    return tree


def translate(tree, provider):
    if isinstance(tree, Boolean):
        if provider == "crossref":
            raise ValueError("Use uma equação nativa revisada para este provedor.")
        if tree.operator == "NOT":
            if provider in {"scopus", "arxiv", "ieee_xplore"}:
                raise ValueError("O provedor exige AND NOT após uma expressão positiva.")
            operand = translate(tree.left, provider)
            return f"-{operand}" if provider == "semantic_scholar" else f"NOT ({operand})"
        if tree.operator == "AND" and isinstance(tree.right, Boolean) and tree.right.operator == "NOT":
            if provider != "semantic_scholar":
                operator = "NOT" if provider in {"ieee_xplore", "openalex"} else "AND NOT"
                return f"({translate(tree.left, provider)} {operator} {translate(tree.right.left, provider)})"
        operator = {"AND": "+", "OR": "|"}.get(tree.operator) if provider == "semantic_scholar" else tree.operator
        return f"({translate(tree.left, provider)} {operator} {translate(tree.right, provider)})"
    fields = {
        "scopus": {None: "TITLE-ABS-KEY", "title": "TITLE", "abstract": "ABS", "keywords": "KEY"},
        "wos": {None: "TS", "title": "TI", "abstract": "AB", "keywords": "AK", "year": "PY"},
        "arxiv": {None: "all", "title": "ti", "abstract": "abs"},
        "ieee_xplore": {None: ""},
        "openalex": {None: ""},
        "springer_nature": {None: "", "year": "year"},
        "springer_oa": {None: "", "year": "year"},
        "nasa_ads": {None: "", "title": "title", "abstract": "abs", "year": "year"},
        "doaj": {None: "", "title": "bibjson.title", "abstract": "bibjson.abstract", "keywords": "bibjson.keywords"},
        "plos": {None: "", "title": "title", "abstract": "abstract"},
        "semantic_scholar": {None: ""},
        "pubmed": {None: "", "title": "Title", "abstract": "Title/Abstract", "keywords": "Other Term",
                   "year": "Date - Publication"},
        "europe_pmc": {None: "", "title": "TITLE", "abstract": "ABSTRACT", "keywords": "KW", "year": "PUB_YEAR"},
    }
    if not tree.phrase and not re.fullmatch(r"[\w.*?/-]+", tree.text):
        raise ValueError("Use uma equação nativa para caracteres especiais.")
    if tree.field == "year" and provider == "scopus":
        return f"PUBYEAR = {tree.text}"
    if provider not in fields:
        if tree.field or tree.phrase or any(c in tree.text for c in "*?"):
            raise ValueError("Equivalência semântica indisponível. Revise a equação nativa.")
        return f"keyword: {tree.text}" if provider == "springer_nature" else tree.text
    mapping = fields[provider]
    if tree.field not in mapping:
        raise ValueError("Campo sem equivalência confirmada neste provedor.")
    tag = mapping[tree.field]
    if provider == "scopus":
        term = tree.text
        if tree.phrase:
            if any(c in term for c in '\\{}*?'):
                raise ValueError("Use uma equação nativa para escapes ou curingas em frases Scopus.")
            term = "{" + term[1:-1] + "}"
        return f"{tag}({term})"
    if provider == "wos":
        return f"{tag}=({tree.text})"
    if provider == "pubmed" and tree.field == "abstract":
        raise ValueError("PubMed não oferece busca exclusiva no resumo.")
    if provider == "pubmed":
        return f"{tree.text}[{tag}]" if tag else tree.text
    return f"{tag}:{tree.text}" if tag else tree.text


APPROXIMATION = ("Busca aproximada por termos positivos. Operadores booleanos, frases exatas "
                 "e restrições por campo podem não ser preservados.")


def positive_terms(tree):
    if isinstance(tree, Term):
        if tree.field != "year":
            yield tree.text.strip('"').replace('\\', ' ').replace('*', ' ').replace('?', ' ')
    elif tree.operator != "NOT":
        yield from positive_terms(tree.left)
        yield from positive_terms(tree.right)


def adapt(tree, provider):
    try:
        if provider in {"crossref", "jstage"}:
            raise ValueError()
        return translate(tree, provider), None
    except ValueError:
        terms = [" ".join(re.findall(r"[\w./-]+", term)) for term in positive_terms(tree)]
        words = " ".join(dict.fromkeys(term for term in terms if term.strip("./-")))
        if not words:
            raise ValueError("A consulta precisa de um termo positivo para esta base.") from None
        if provider in {"springer_nature", "springer_oa"}:
            return f"keyword:{words}", APPROXIMATION
        if provider in {"crossref", "ieee_xplore", "semantic_scholar", "pubmed", "openalex", "jstage"}:
            return words, APPROXIMATION
        expression = " OR ".join(translate(Term(word), provider) for word in dict.fromkeys(words.split()))
        return f"({expression})", APPROXIMATION
