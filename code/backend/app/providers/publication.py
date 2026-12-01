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
            return f"{self.clauses} {expression}"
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
