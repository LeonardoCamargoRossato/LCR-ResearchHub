from .common import fetch, values

URL = "https://api.springernature.com/meta/v2/json"


def page(client, profile, query, offset, size):
    return request_page(client, URL, profile, query, offset, size)


def request_page(client, url, profile, query, offset, size):
    data, quota = fetch(client, url, {"api_key": profile.api_key.get_secret_value(), "q": query,
                                     "s": offset + 1, "p": size}, {})
    return int(data["result"][0]["total"]), data.get("records", []), offset + size, quota


def normalize(raw):
    urls = values(raw.get("url"), "value") or []
    return {"source_record_id": raw.get("identifier") or raw.get("doi"), "title": raw.get("title"),
            "doi": raw.get("doi"), "authors": values(raw.get("creators"), "creator"),
            "publication_date": raw.get("publicationDate"), "source_title": raw.get("publicationName") or raw.get("journalTitle"),
            "abstract": raw.get("abstract"), "author_keywords": raw.get("keyword"),
            "publisher": raw.get("publisher"), "document_type": raw.get("contentType"),
            "language": raw.get("language"), "issn": raw.get("issn"), "isbn": raw.get("isbn"),
            "source_url": next(iter(urls), None), "open_access": raw.get("openaccess")}
