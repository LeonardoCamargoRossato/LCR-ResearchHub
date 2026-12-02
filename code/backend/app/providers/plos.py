"""Collect indexed PLOS article metadata through the official Solr API."""
from .common import fetch

URL = "https://api.plos.org/search"
FIELDS = "id,title_display,abstract,author_display,journal,publication_date,article_type,subject,reference,issn"


def page(client, profile, query, offset, size):
    data, quota = fetch(client, URL, {"q": query, "fq": "doc_type:full", "fl": FIELDS, "wt": "json",
                                     "start": offset, "rows": size, "sort": "id asc"}, {})
    series = data["response"]
    return int(series["numFound"]), series.get("docs", []), offset + size, quota


def normalize(raw):
    return {"source_record_id": raw.get("id"), "doi": raw.get("id"), "title": raw.get("title_display"),
            "abstract": raw.get("abstract"), "authors": raw.get("author_display"), "source_title": raw.get("journal"),
            "publication_date": raw.get("publication_date"), "document_type": raw.get("article_type"),
            "subject_areas": raw.get("subject"), "references": raw.get("reference"), "issn": raw.get("issn")}
