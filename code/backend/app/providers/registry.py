from dataclasses import dataclass

from .publication import plan

from . import arxiv, crossref, europe_pmc, ieee_xplore, nasa_ads, doaj, plos, springer_oa, openalex, aps_harvest, jstage, pubmed, scopus, semantic_scholar, springer_nature, wos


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
        publication = plan(key, True)
        return dict(id=key, filename=NAMES[key], name=self.name, institution=self.institution, documentation=self.documentation,
                    authentication=self.authentication, pagination=self.pagination, fields=self.fields,
                    operators=self.operators, filters=[f for f in self.fields if f == "year"],
                    response_format=self.format, page_cap=self.cap, request_interval_seconds=self.delay,
                    adapter_version="4", implementation="implemented",
                    group="primary" if key in PRIMARY else "complementary",
                    activation_requires_validation=key not in {"scopus", "wos", "ieee_xplore", "springer_nature"} | BASE_COMPLEMENTARY,
                    journal_filters=publication.describe(), journal_limitation=publication.limitation,
                    metadata_capabilities=["doi", "title", "authors", "abstract", "publication_date"]
                    + (["affiliations", "citation_count", "references"] if key in {"scopus", "wos", "openalex"} else []))


BOOLEAN = ("AND", "OR", "AND NOT")
PRIMARY = {"scopus", "wos", "ieee_xplore", "springer_nature", "nasa_ads", "springer_oa", "openalex", "doaj"}
BASE_COMPLEMENTARY = {"arxiv", "crossref"}


PROVIDERS = {
    "scopus": Provider("Scopus", "Elsevier", "https://dev.elsevier.com/scopus.html", "key + optional institutional token", "cursor/offset", ("title", "abstract", "keywords", "year"), BOOLEAN),
    "wos": Provider("Web of Science", "Clarivate", "https://developer.clarivate.com/apis", "key", "page/offset", ("title", "abstract", "keywords", "year"), BOOLEAN),
    "ieee_xplore": Provider("IEEE Xplore", "IEEE", "https://developer.ieee.org/docs/read/Metadata_API_details", "key", "offset", (), BOOLEAN, cap=2000),
    "springer_nature": Provider("Springer Nature", "Springer Nature", "https://dev.springernature.com/docs/api-endpoints/metadata-api/", "key", "offset", ()),
    "nasa_ads": Provider("NASA ADS / SciX", "NASA / Smithsonian", "https://adsabs.github.io/scixhelp/api-scix/", "token", "offset", ("title", "abstract", "year"), BOOLEAN),
    "springer_oa": Provider("Springer Nature Open Access", "Springer Nature", "https://dev.springernature.com/docs/api-endpoints/open-access/", "key", "offset", ()),
    "doaj": Provider("DOAJ", "DOAJ", "https://doaj.org/api/", "none", "page", ("title", "abstract", "keywords"), BOOLEAN),
    "aps_harvest": Provider("APS Harvest — Open Access", "APS", "https://harvest.aps.org/docs/harvest-api", "optional key", "singleton", ()),
    "jstage": Provider("J-STAGE", "JST", "https://www.jstage.jst.go.jp/static/pages/JstageServices/TAB3/-char/en", "none", "offset", ("title",), format="Atom"),
    "plos": Provider("PLOS", "PLOS", "https://api.plos.org/solr/search-fields/", "none", "offset", ("title", "abstract"), BOOLEAN),
    "semantic_scholar": Provider("Semantic Scholar", "Allen Institute for AI", "https://api.semanticscholar.org/api-docs/graph", "optional key", "token", (), BOOLEAN),
    "arxiv": Provider("arXiv", "Cornell University", "https://info.arxiv.org/help/api/user-manual.html", "none", "offset", ("title", "abstract"), BOOLEAN, "Atom", 3, 30000),
    "crossref": Provider("Crossref", "Crossref", "https://www.crossref.org/documentation/retrieve-metadata/rest-api/", "none", "cursor", ()),
    "openalex": Provider("OpenAlex", "OurResearch", "https://help.openalex.org/api/", "key", "cursor", (), BOOLEAN),
    "pubmed": Provider("PubMed", "NCBI", "https://www.ncbi.nlm.nih.gov/sites/books/NBK25499/", "optional key", "offset", ("title", "keywords", "year"), BOOLEAN, format="JSON + XML", cap=10000),
    "europe_pmc": Provider("Europe PMC", "EMBL-EBI", "https://europepmc.org/RestfulWebService", "none", "cursor", ("title", "abstract", "keywords", "year"), BOOLEAN),
}
ADAPTERS = {
    "scopus": scopus, "wos": wos, "ieee_xplore": ieee_xplore, "springer_nature": springer_nature,
    "nasa_ads": nasa_ads, "springer_oa": springer_oa, "doaj": doaj, "plos": plos, "aps_harvest": aps_harvest, "jstage": jstage,
    "semantic_scholar": semantic_scholar, "arxiv": arxiv, "crossref": crossref, "openalex": openalex,
    "pubmed": pubmed, "europe_pmc": europe_pmc,
}
NAMES = {
    "scopus": "Scopus", "wos": "WebOfScience", "ieee_xplore": "IEEEXplore", "springer_nature": "SpringerNature",
    "nasa_ads": "SciX", "springer_oa": "SpringerOpenAccess", "doaj": "DOAJ", "plos": "PLOS",
    "aps_harvest": "APSHarvest", "jstage": "J-STAGE",
    "semantic_scholar": "SemanticScholar", "arxiv": "arXiv", "crossref": "Crossref", "openalex": "OpenAlex",
    "pubmed": "PubMed", "europe_pmc": "EuropePMC",
}

DIAGNOSTIC = dict.fromkeys(PROVIDERS, "bibliometrics") | {
    "scopus": 'TITLE-ABS-KEY("naturalistic decision making")',
    "wos": 'TS=("naturalistic decision making")',
    "arxiv": "all:bibliometrics",
    "springer_nature": "keyword: bibliometrics",
    "springer_oa": "keyword: bibliometrics",
    "aps_harvest": aps_harvest.DIAGNOSTIC,
    "jstage": "journal",
}
COLLECTION = {key: provider.name for key, provider in PROVIDERS.items()} | {
    "wos": "Web of Science Core Collection (WOS)",
}


def initial_offset(provider):
    if provider in {"scopus", "crossref", "europe_pmc", "openalex"}:
        return "*"
    return None if provider == "semantic_scholar" else 0
