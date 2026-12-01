from .common import fetch

URL = "https://api.crossref.org/works"


def page(client, profile, query, offset, size, *, filters=None):
    data, quota = fetch(client, URL, {"query.bibliographic": query, "cursor": offset, "rows": size, **(filters or {})}, {})
    message = data["message"]
    rows = message["items"]
    return int(message["total-results"]), rows, message.get("next-cursor") if rows else None, quota


def normalize(raw):
    authors = raw.get("author") or []
    parts = (raw.get("published") or {}).get("date-parts") or [[]]
    date = parts[0]
    return {"source_record_id": raw.get("DOI"), "doi": raw.get("DOI"), "title": next(iter(raw.get("title") or []), None),
            "authors": authors, "affiliations": [aff for author in authors for aff in author.get("affiliation", [])],
            "publication_year": date[0] if date else None,
            "publication_date": "-".join(str(p).zfill(2 if index else 4) for index, p in enumerate(date)) or None,
            "source_title": next(iter(raw.get("container-title") or []), None), "publisher": raw.get("publisher"),
            "abstract": raw.get("abstract"), "document_type": raw.get("type"), "language": raw.get("language"),
            "citation_count": raw.get("is-referenced-by-count"), "references": raw.get("reference"),
            "issn": raw.get("ISSN"), "isbn": raw.get("ISBN"), "source_url": raw.get("URL"), "license": raw.get("license")}
