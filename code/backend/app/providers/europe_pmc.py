from .common import ProviderError, fetch

URL = "https://www.ebi.ac.uk/EuropePMC/webservices/rest/search"


def page(client, profile, query, offset, size):
    data, quota = fetch(client, URL, {"query": query, "cursorMark": offset, "pageSize": size,
                                     "resultType": "core", "format": "json"}, {})
    total = int(data["hitCount"])
    if total == 0:
        return 0, [], None, quota
    rows = (data.get("resultList") or {}).get("result")
    if not isinstance(rows, list):
        raise ProviderError("Resposta incompleta", "Europe PMC retornou um resultado sem lista de registros.",
                            status=200, quota=quota)
    return total, rows, data.get("nextCursorMark"), quota


def normalize(raw):
    jid = raw.get("journalInfo") or {}
    journal = jid.get("journal") or {}
    return {"source_record_id": raw["source"] + ":" + raw["id"], "doi": raw.get("doi"),
            "title": raw.get("title"), "authors": raw.get("authorList") or raw.get("authorString"),
            "affiliations": [a["authorAffiliationDetailsList"] for a in (raw.get("authorList") or {}).get("author", [])
                             if a.get("authorAffiliationDetailsList")],
            "publication_year": raw.get("pubYear"), "publication_date": raw.get("firstPublicationDate"),
            "source_title": journal.get("title"), "abstract": raw.get("abstractText"),
            "author_keywords": (raw.get("keywordList") or {}).get("keyword"),
            "document_type": (raw.get("pubTypeList") or {}).get("pubType"), "language": raw.get("language"),
            "citation_count": raw.get("citedByCount"), "issn": journal.get("issn"),
            "open_access": raw.get("isOpenAccess"), "source_url": f"https://europepmc.org/article/{raw['source']}/{raw['id']}"}


def references(client, profile, record, cancel):
    endpoint = URL.removesuffix("/search") + "/{source}/{id}/references"
    source, _, identifier = record["source_record_id"].partition(":")
    if not source.isalnum() or not identifier.isalnum():
        return {}, endpoint
    url = endpoint.replace("{source}", source).replace("{id}", identifier)
    page = 1
    rows = []
    while not cancel.is_set():
        data, _ = fetch(client, url, {"page": page, "pageSize": 100, "format": "json"}, {})
        batch = (data.get("referenceList") or {}).get("reference") or []
        rows.extend(batch)
        if len(rows) >= int(data["hitCount"]):
            return {"references": rows or None}, endpoint
        if not batch:
            raise ProviderError("Resposta incompleta", "Paginação de referências terminou antes do total.")
        page += 1
    return {"references": rows or None, "references_partial": True}, endpoint
