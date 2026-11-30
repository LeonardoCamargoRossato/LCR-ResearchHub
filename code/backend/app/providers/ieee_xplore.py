from .common import fetch

URL = "https://ieeexploreapi.ieee.org/api/v1/search/articles"


def page(client, profile, query, offset, size):
    data, quota = fetch(client, URL, {"apikey": profile.api_key.get_secret_value(), "querytext": query,
                                     "start_record": offset + 1, "max_records": size}, {})
    return int(data["total_records"]), data.get("articles", []), offset + size, quota


def normalize(raw):
    authors = (raw.get("authors") or {}).get("authors") or []
    return {"source_record_id": str(raw["article_number"]), "title": raw.get("title"), "doi": raw.get("doi"),
            "authors": [a.get("full_name") for a in authors], "affiliations": [a["affiliation"] for a in authors if a.get("affiliation")],
            "publication_year": raw.get("publication_year"), "publication_date": raw.get("publication_date"),
            "source_title": raw.get("publication_title"), "publisher": raw.get("publisher"),
            "abstract": raw.get("abstract"), "indexed_keywords": raw.get("index_terms"),
            "document_type": raw.get("content_type"), "citation_count": raw.get("citing_paper_count"),
            "issn": raw.get("issn"), "isbn": raw.get("isbn"), "source_url": raw.get("abstract_url"),
            "open_access": raw.get("access_type")}
