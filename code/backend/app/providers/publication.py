"""Provider-side publication filters. Acquisition never removes returned records."""
from dataclasses import dataclass

from . import openalex


@dataclass(frozen=True)
class Publication:
    clauses: str = ""
    parameters: tuple[tuple[str, str], ...] = ()
    limitation: str | None = None

    def query(self, expression):
        if not self.clauses:
            return expression
        if self.clauses == "type:Journal":
            return f"{expression} {self.clauses}"
        return f"({expression}) AND {self.clauses}"

    def describe(self):
        return [*([self.clauses] if self.clauses else []), *(f"{key}={value}" for key, value in self.parameters)]


PARTIAL = "A API filtra por periódico, mas pode retornar outros tipos de documento do periódico."
UNSUPPORTED = "O filtro exclusivo de artigos de periódicos não está disponível para esta base."
PREPRINTS = "arXiv é uma exceção: os resultados são pré-prints e têm CSV próprio."
PLANS = {
    "scopus": Publication("SRCTYPE(j) AND (DOCTYPE(ar) OR DOCTYPE(re))"),
    "wos": Publication("(DT=(Article OR Review)) NOT DT=(Proceedings Paper OR Book Chapter OR Early Access OR Editorial Material)"),
    "ieee_xplore": Publication(parameters=(("content_type", "Journals"),), limitation=PARTIAL),
    "springer_nature": Publication("type:Journal", limitation=PARTIAL),
    "springer_oa": Publication("type:Journal", limitation=PARTIAL),
    "nasa_ads": Publication("property:refereed AND (doctype:article OR doctype:review)"),
    "plos": Publication(limitation=PARTIAL),
    "aps_harvest": Publication(limitation="APS Harvest consulta apenas o DOI informado; a licença é a do registro retornado."),
    "jstage": Publication(limitation=UNSUPPORTED),
    "doaj": Publication(limitation=PARTIAL),
    "crossref": Publication(parameters=(("filter", "type:journal-article"),),
                            limitation="Crossref filtra journal-article, mas não distingue todos os subtipos editoriais."),
    "openalex": Publication(parameters=(("filter", openalex.JOURNALS),),
                            limitation="A classificação de artigos e revisões no OpenAlex depende dos metadados indexados."),
    "pubmed": Publication('("Journal Article"[Publication Type] OR "Review"[Publication Type] OR "Systematic Review"[Publication Type]) '
                          'AND NOT ("Editorial"[Publication Type] OR "Preprint"[Publication Type] OR "Congress"[Publication Type])'),
    "semantic_scholar": Publication(parameters=(("publicationTypes", "JournalArticle,Review,MetaAnalysis"),),
                                    limitation="Semantic Scholar usa os tipos indexados e não confirma periódico para todas as revisões."),
    "europe_pmc": Publication('(PUB_TYPE:"journal article" OR PUB_TYPE:review OR PUB_TYPE:"systematic review") '
                              'AND NOT (PUB_TYPE:editorial OR PUB_TYPE:preprint OR SRC:PPR)',
                              limitation="Europe PMC usa os tipos indexados e não confirma periódico para todas as revisões."),
    "arxiv": Publication(limitation=PREPRINTS),
}


def plan(provider, journals_only):
    if provider == "arxiv":
        return PLANS[provider]
    if not journals_only:
        return Publication()
    return PLANS.get(provider, Publication(limitation=UNSUPPORTED))


def with_restrictions(provider, journals_only, start=None, end=None, issn=None):
    base = plan(provider, journals_only)
    clauses = []
    params = dict(base.parameters)
    notes = [base.limitation] if base.limitation else []
    if start or end:
        low, high = start or 1000, end or 2999
        if provider == "crossref":
            values = [f"from-pub-date:{start}-01-01"] if start else []
            if end:
                values.append(f"until-pub-date:{end}-12-31")
            params["filter"] = ",".join(filter(None, [params.get("filter"), *values]))
        elif provider == "jstage":
            if start:
                params["pubyearfrom"] = str(start)
            if end:
                params["pubyearto"] = str(end)
        elif provider == "ieee_xplore":
            if start:
                params["start_year"] = str(start)
            if end:
                params["end_year"] = str(end)
        elif provider == "openalex":
            params["filter"] = ",".join(filter(None, [params.get("filter"), f"publication_year:{low}-{high}"]))
        elif provider == "scopus":
            if start:
                clauses.append(f"PUBYEAR > {start - 1}")
            if end:
                clauses.append(f"PUBYEAR < {end + 1}")
        elif provider == "europe_pmc":
            clauses.append(f"PUB_YEAR:[{low} TO {high}]")
        elif provider == "nasa_ads":
            clauses.append(f"year:[{low} TO {high}]")
        elif provider == "wos":
            clauses.append(f"PY=({low}-{high})")
        elif provider == "pubmed":
            clauses.append(f'{low}[dp]:{high}[dp]')
        elif provider == "semantic_scholar":
            params["year"] = f"{start or ''}-{end or ''}"
        else:
            notes.append("Esta base não aplicou o intervalo de publicação solicitado.")
    if issn:
        if provider == "crossref":
            params["filter"] = ",".join(filter(None, [params.get("filter"), f"issn:{issn}"]))
        elif provider in {"ieee_xplore", "jstage"}:
            params["issn"] = issn
        elif provider == "openalex":
            params["filter"] = ",".join(filter(None, [params.get("filter"), f"primary_location.source.issn:{issn}"]))
        elif provider == "scopus":
            clauses.append(f"ISSN({issn.replace('-', '')})")
        elif provider == "wos":
            clauses.append(f"IS=({issn})")
        else:
            notes.append("Esta base não aplicou a restrição de ISSN solicitada.")
    return Publication(" AND ".join(filter(None, [base.clauses, *clauses])),
                       tuple(params.items()), " ".join(notes) or None)
