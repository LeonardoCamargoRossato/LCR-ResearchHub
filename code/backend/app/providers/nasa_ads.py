"""SciX/ADS bibliographic search."""
from .common import fetch

URL = "https://api.adsabs.harvard.edu/v1/search/query"
FIELDS = "bibcode,doi,title,abstract,author,aff,pub,pubdate,year,keyword,doctype,property,citation_count,reference,identifier"


def page(client, profile, query, offset, size):
    data, quota = fetch(client, URL, {"q": query, "fl": FIELDS, "start": offset, "rows": size,
                                     "sort": "bibcode asc"}, {"Authorization": "Bearer " + profile.api_key.get_secret_value()})
    result = data["response"]
    return int(result["numFound"]), result.get("docs", []), offset + size, quota


def normalize(raw):
    doi = raw.get("doi") or []
    title = raw.get("title") or []
    return {"source_record_id": raw.get("bibcode"), "doi": next(iter(doi), None), "source_dois": doi,
            "title": next(iter(title), None), "abstract": raw.get("abstract"), "authors": raw.get("author"),
            "affiliations": raw.get("aff"), "source_title": raw.get("pub"), "publication_date": raw.get("pubdate"),
            "publication_year": raw.get("year"), "indexed_keywords": raw.get("keyword"),
            "document_type": raw.get("doctype"), "classification": raw.get("property"),
            "citation_count": raw.get("citation_count"), "references": raw.get("reference"),
            "source_url": "https://ui.adsabs.harvard.edu/abs/" + raw["bibcode"] if raw.get("bibcode") else None}
