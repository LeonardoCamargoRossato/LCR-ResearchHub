from dataclasses import dataclass

from . import arxiv, crossref, europe_pmc, ieee_xplore, pubmed, scopus, semantic_scholar, springer_nature, wos


@dataclass(frozen=True)
class Provider:
    name: str
    institution: str
    documentation: str
    authentication: str
    pagination: str
    fields: tuple[str, ...]
    operators: tuple[str, ...] = ()
    format: str = "JSON"
    delay: float = 1
    cap: int | None = None

    def catalog(self, key):
        return dict(id=key, filename=NAMES[key], name=self.name, institution=self.institution, documentation=self.documentation,
                    authentication=self.authentication, pagination=self.pagination, fields=self.fields,
                    operators=self.operators, filters=[f for f in self.fields if f == "year"],
                    response_format=self.format, page_cap=self.cap, request_interval_seconds=self.delay,
                    adapter_version="3", implementation="implemented", live_validated=False)


BOOLEAN = ("AND", "OR", "AND NOT")
PROVIDERS = {
    "scopus": Provider("Scopus", "Elsevier", "https://dev.elsevier.com/scopus.html", "key + optional institutional token", "cursor/offset", ("title", "abstract", "keywords", "year"), BOOLEAN),
    "wos": Provider("Web of Science", "Clarivate", "https://developer.clarivate.com/apis", "key", "page/offset", ("title", "abstract", "keywords", "year"), BOOLEAN),
    "ieee_xplore": Provider("IEEE Xplore", "IEEE", "https://developer.ieee.org/docs/read/Metadata_API_details", "key", "offset", (), BOOLEAN, cap=2000),
    "semantic_scholar": Provider("Semantic Scholar", "Allen Institute for AI", "https://api.semanticscholar.org/api-docs/graph", "optional key", "token", (), BOOLEAN),
    "springer_nature": Provider("Springer Nature", "Springer Nature", "https://dev.springernature.com/docs/api-endpoints/metadata-api/", "key", "offset", ()),
    "arxiv": Provider("arXiv", "Cornell University", "https://info.arxiv.org/help/api/user-manual.html", "none", "offset", ("title", "abstract"), BOOLEAN, "Atom", 3, 30000),
    "crossref": Provider("Crossref", "Crossref", "https://www.crossref.org/documentation/retrieve-metadata/rest-api/", "none", "cursor", ()),
    "pubmed": Provider("PubMed", "NCBI", "https://www.ncbi.nlm.nih.gov/sites/books/NBK25499/", "optional key", "offset", ("title", "keywords", "year"), BOOLEAN, format="JSON + XML", cap=10000),
    "europe_pmc": Provider("Europe PMC", "EMBL-EBI", "https://europepmc.org/RestfulWebService", "none", "cursor", ("title", "abstract", "keywords", "year"), BOOLEAN),
}
ADAPTERS = dict(zip(PROVIDERS, (scopus, wos, ieee_xplore, semantic_scholar, springer_nature, arxiv, crossref, pubmed, europe_pmc), strict=True))
NAMES = dict(zip(PROVIDERS, ("Scopus", "WebOfScience", "IEEEXplore", "SemanticScholar",
                            "SpringerNature", "arXiv", "Crossref", "PubMed", "EuropePMC"), strict=True))
DIAGNOSTIC = dict.fromkeys(PROVIDERS, "bibliometrics") | {
    "scopus": 'TITLE-ABS-KEY("naturalistic decision making")',
    "wos": 'TS=("naturalistic decision making")',
    "arxiv": "all:bibliometrics",
}
COLLECTION = {key: provider.name for key, provider in PROVIDERS.items()} | {
    "wos": "Web of Science Core Collection (WOS)",
}


def initial_offset(provider):
    if provider in {"scopus", "crossref", "europe_pmc"}:
        return "*"
    return None if provider == "semantic_scholar" else 0
