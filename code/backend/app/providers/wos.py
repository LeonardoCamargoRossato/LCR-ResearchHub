from .common import ProviderError, fetch, list_of, values

URL = "https://api.clarivate.com"


def headers(profile):
    return {"X-ApiKey": profile.api_key.get_secret_value(), "Accept": "application/json"}


def page(client, profile, query, offset, size):
    if profile.mode == "starter":
        data, quota = fetch(client, URL + "/apis/wos-starter/v1/documents", {
            "db": "WOS", "q": query, "page": offset // size + 1, "limit": size,
        }, headers(profile))
        return int(data["metadata"]["total"]), data.get("hits", []), offset + size, quota
    data, quota = fetch(client, URL + "/api/wos", {
        "databaseId": "WOS", "usrQuery": query, "firstRecord": offset + 1, "count": size,
    }, headers(profile))
    records = data.get("Data", {}).get("Records", {}).get("records", {}).get("REC")
    return int(data["QueryResult"]["RecordsFound"]), list_of(records), offset + size, quota


def normalize(raw):
    if "UID" in raw:
        return expanded(raw)
    ids = raw.get("identifiers") or {}
    source = raw.get("source") or {}
    names = (raw.get("names") or {}).get("authors")
    citations = next((citation.get("count") for citation in raw.get("citations", [])
                      if citation.get("db") == "WOS"), None)
    return {
        "source_record_id": raw.get("uid"), "title": raw.get("title"), "doi": next(iter(list_of(ids.get("doi"))), None),
        "issn": ids.get("issn"), "eissn": ids.get("eissn"), "isbn": ids.get("isbn"),
        "authors": values(names, "displayName"), "author_ids": values(names, "researcherId"),
        "orcid": values(names, "orcid"), "publication_year": source.get("publishYear"),
        "publication_date": source.get("publishDate"), "source_title": source.get("sourceTitle"),
        "volume": source.get("volume"), "issue": source.get("issue"), "pages": source.get("pages"),
        "author_keywords": (raw.get("keywords") or {}).get("authorKeywords"),
        "document_type": raw.get("types"), "citation_count": citations,
        "source_url": (raw.get("links") or {}).get("record"),
    }


def expanded(raw):
    static = raw.get("static_data", {})
    summary = static.get("summary", {})
    full = static.get("fullrecord_metadata", {})
    item = raw.get("dynamic_data", {}).get("citation_related", {})
    identifiers = raw.get("dynamic_data", {}).get("cluster_related", {}).get("identifiers", {})
    ids = {entry.get("type"): entry.get("value") for entry in list_of(identifiers.get("identifier"))}
    titles = {entry.get("type"): entry.get("content") for entry in list_of(summary.get("titles", {}).get("title"))}
    names = [name for name in list_of(summary.get("names", {}).get("name"))
             if name.get("role") in {"author", None}]
    addresses = list_of(full.get("addresses", {}).get("address_name"))
    specs = [address.get("address_spec", {}) for address in addresses]
    info = summary.get("pub_info", {})
    citations = next((entry.get("local_count") for entry in list_of(
        item.get("tc_list", {}).get("silo_tc")
    ) if entry.get("coll_id") == "WOS"), None)
    return {
        "source_record_id": raw.get("UID"), "title": titles.get("item"), "source_title": titles.get("source"),
        "doi": ids.get("doi"), "issn": ids.get("issn"), "eissn": ids.get("eissn"), "isbn": ids.get("isbn"),
        "authors": values(names, "full_name") or values(names, "display_name"),
        "author_ids": values(names, "r_id"), "orcid": values(names, "orcid_id"),
        "publication_year": info.get("pubyear"), "publication_date": info.get("sortdate"),
        "volume": info.get("vol"), "issue": info.get("issue"), "pages": info.get("page"),
        "document_type": summary.get("doctypes", {}).get("doctype"),
        "abstract": [entry.get("abstract_text", {}).get("p") for entry in list_of(
            full.get("abstracts", {}).get("abstract"))] or None,
        "author_keywords": full.get("keywords", {}).get("keyword"),
        "keywords_plus": static.get("item", {}).get("keywords_plus", {}).get("keyword"),
        "affiliations": addresses or None,
        "institutions": [org for spec in specs for org in list_of(spec.get("organizations", {}).get("organization"))] or None,
        "countries": values(specs, "country"),
        "subject_areas": full.get("category_info", {}).get("subjects", {}).get("subject"),
        "language": full.get("languages", {}).get("language"),
        "funding": full.get("fund_ack"), "citation_count": citations,
        "open_access": full.get("open_access"),
    }


def reference_page(client, profile, identifier, first, size):
    data, _ = fetch(client, URL + "/api/wos/references", {
        "databaseId": "WOS", "uniqueId": identifier, "firstRecord": first, "count": size,
    }, headers(profile))
    return int(data["QueryResult"]["RecordsFound"]), data.get("Data") or []


def enrich(client, profile, record, cancel):
    references = []
    size = 50
    while not cancel.wait(1):
        total, batch = reference_page(client, profile, record["source_record_id"], len(references) + 1, size)
        if not batch and len(references) < total:
            raise ProviderError("Resposta incompleta", "A paginação de referências terminou antes do total.")
        references.extend(batch)
        if len(references) >= total:
            break
    return {"references": references or None}
