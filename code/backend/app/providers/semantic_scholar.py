from .common import fetch, values

URL = "https://api.semanticscholar.org/graph/v1/paper/search/bulk"
FIELDS = "paperId,externalIds,title,authors,year,publicationDate,journal,venue,abstract,publicationTypes,citationCount,referenceCount,openAccessPdf,isOpenAccess,url"


def page(client, profile, query, offset, size, *, filters=None):
    headers = {"x-api-key": profile.api_key.get_secret_value()} if profile else {}
    params = {"query": query, "fields": FIELDS, **(filters or {})}
    if offset is not None:
        params["token"] = offset
    data, quota = fetch(client, URL, params, headers)
    # Bulk search reports an estimate. Exhaustion is indicated by the token.
    return int(data["total"]), data["data"], data.get("token"), quota


def normalize(raw):
    return {"source_record_id": raw.get("paperId"), "doi": (raw.get("externalIds") or {}).get("DOI"),
            "title": raw.get("title"), "authors": values(raw.get("authors"), "name"),
            "author_ids": values(raw.get("authors"), "authorId"),
            "publication_year": raw.get("year"), "publication_date": raw.get("publicationDate"),
            "source_title": (raw.get("journal") or {}).get("name") or raw.get("venue"),
            "abstract": raw.get("abstract"), "document_type": raw.get("publicationTypes"),
            "citation_count": raw.get("citationCount"), "open_access": raw.get("isOpenAccess"),
            "source_url": raw.get("url"), "reference_count": raw.get("referenceCount"),
            "external_ids": raw.get("externalIds"), "open_access_pdf_metadata": raw.get("openAccessPdf")}


def references(client, profile, record, cancel):
    from .common import ProviderError

    endpoint = URL.removesuffix("/search/bulk") + "/{paper_id}/references"
    identifier = record["source_record_id"]
    if not isinstance(identifier, str) or not identifier.isalnum():
        return {}, endpoint
    headers = {"x-api-key": profile.api_key.get_secret_value()} if profile else {}
    offset = 0
    rows = []
    while not cancel.is_set():
        data, _ = fetch(client, endpoint.replace("{paper_id}", identifier),
                        {"offset": offset, "limit": 100, "fields": "paperId,title,authors,year,externalIds"}, headers)
        rows.extend(data["data"])
        following = data.get("next")
        if following is None:
            return {"references": rows or None}, endpoint
        if following <= offset or not data["data"]:
            raise ProviderError("Resposta incompleta", "Paginação de referências sem avanço.")
        offset = following
    return {"references": rows or None, "references_partial": True}, endpoint
