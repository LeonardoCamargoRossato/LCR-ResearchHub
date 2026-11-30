from .common import fetch, values

URL = "https://api.semanticscholar.org/graph/v1/paper/search/bulk"
FIELDS = "paperId,externalIds,title,authors,year,publicationDate,journal,venue,abstract,publicationTypes,citationCount,openAccessPdf,isOpenAccess,url"


def page(client, profile, query, offset, size):
    headers = {"x-api-key": profile.api_key.get_secret_value()} if profile else {}
    params = {"query": query, "fields": FIELDS}
    if offset is not None:
        params["token"] = offset
    data, quota = fetch(client, URL, params, headers)
    # Bulk search reports an estimate. Exhaustion is indicated by the token.
    return int(data["total"]), data["data"], data.get("token"), quota


def normalize(raw):
    return {"source_record_id": raw.get("paperId"), "doi": (raw.get("externalIds") or {}).get("DOI"),
            "title": raw.get("title"), "authors": values(raw.get("authors"), "name"),
            "publication_year": raw.get("year"), "publication_date": raw.get("publicationDate"),
            "source_title": (raw.get("journal") or {}).get("name") or raw.get("venue"),
            "abstract": raw.get("abstract"), "document_type": raw.get("publicationTypes"),
            "citation_count": raw.get("citationCount"), "open_access": raw.get("isOpenAccess"),
            "source_url": raw.get("url")}
