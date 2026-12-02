from urllib.parse import quote

from .common import fetch, values

URL = "https://doaj.org/api/search/articles"


def page(client, profile, query, offset, size):
    data, quota = fetch(client, f"{URL}/{quote(query, safe='')}", {"page": offset // size + 1, "pageSize": size}, {})
    return int(data["total"]), data.get("results", []), offset + size, quota


def normalize(raw):
    article = raw.get("bibjson") or {}
    journal = article.get("journal") or {}
    ids = {i.get("type", "").lower(): i.get("id") for i in article.get("identifier", [])}
    authors = article.get("author") or []
    return {"source_record_id": raw.get("id"), "doi": ids.get("doi"), "title": article.get("title"),
            "abstract": article.get("abstract"), "authors": authors, "affiliations": values(authors, "affiliation"),
            "publication_year": article.get("year"), "author_keywords": article.get("keywords"),
            "source_title": journal.get("title"), "publisher": journal.get("publisher"),
            "issn": [value for key, value in ids.items() if key in {"pissn", "eissn", "issn"}],
            "license": article.get("license") or journal.get("license"),
            "source_url": next(iter(values(article.get("link"), "url") or []), None)}
