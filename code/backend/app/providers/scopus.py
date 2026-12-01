from urllib.parse import quote

from .common import ProviderError, fetch, values

URL = "https://api.elsevier.com/content"


def headers(profile):
    result = {"X-ELS-APIKey": profile.api_key.get_secret_value(), "Accept": "application/json"}
    if profile.token:
        result["X-ELS-Insttoken"] = profile.token.get_secret_value()
    return result


def page(client, profile, query, offset, size):
    pagination = {"cursor": offset} if isinstance(offset, str) else {"start": offset}
    data, quota = fetch(client, URL + "/search/scopus", {
        "query": query, "count": size, "view": "STANDARD", **pagination,
    }, headers(profile))
    search = data["search-results"]
    total = int(search["opensearch:totalResults"])
    records = search.get("entry", []) if total else []
    cursor = search.get("cursor", {}).get("@next")
    return total, records, cursor if isinstance(offset, str) else offset + len(records), quota


def normalize(raw):
    affiliation = raw.get("affiliation")
    links = {link.get("@ref"): link.get("@href") for link in raw.get("link", [])}
    return {
        "source_record_id": raw.get("eid"), "doi": raw.get("prism:doi"), "title": raw.get("dc:title"),
        "authors": values(raw.get("author"), "authname") or raw.get("dc:creator"),
        "abstract": raw.get("dc:description"), "author_keywords": raw.get("authkeywords"),
        "author_ids": values(raw.get("author"), "authid"), "publication_date": raw.get("prism:coverDate"),
        "affiliations": affiliation, "institutions": values(affiliation, "affilname"),
        "countries": values(affiliation, "affiliation-country"),
        "source_title": raw.get("prism:publicationName"), "document_type": raw.get("subtypeDescription"),
        "volume": raw.get("prism:volume"), "issue": raw.get("prism:issueIdentifier"),
        "pages": raw.get("prism:pageRange"), "issn": raw.get("prism:issn"), "eissn": raw.get("prism:eIssn"),
        "isbn": raw.get("prism:isbn"), "citation_count": raw.get("citedby-count"),
        "open_access": raw.get("openaccess"), "source_url": links.get("scopus"),
    }


def detail(client, profile, record, view="META_ABS"):
    doi = record.get("doi")
    eid = record.get("source_record_id")
    if isinstance(doi, str) and doi.strip().startswith("10.") and "/" in doi and not {".", ".."}.intersection(doi.strip().split("/")):
        endpoint = URL + "/abstract/doi/{doi}"
        url = endpoint.replace("{doi}", quote(doi.strip(), safe="/"))
    elif isinstance(eid, str) and eid.startswith("2-s2.0-") and eid[7:].isdigit():
        endpoint = URL + "/abstract/eid/{eid}"
        url = endpoint.replace("{eid}", eid)
    else:
        return {}, None, {}, None
    data, quota = fetch(client, url, {"view": view}, headers(profile))
    if "abstracts-retrieval-response" not in data:
        raise ProviderError("Resposta incompleta", "Estrutura de Abstract Retrieval inesperada.", status=200, quota=quota)
    abstract = data["abstracts-retrieval-response"]
    core = abstract.get("coredata") or {}
    authors = (abstract.get("authors") or {}).get("author")
    return {
        "abstract": core.get("dc:description"),
        "publisher": core.get("dc:publisher"),
        "authors": values(authors, "ce:indexed-name"),
        "author_ids": values(authors, "@auid"), "orcid": values(authors, "orcid"),
        "affiliations": abstract.get("affiliation"),
        "author_keywords": values((abstract.get("authkeywords") or {}).get("author-keyword"), "$"),
        "indexed_keywords": values((abstract.get("idxterms") or {}).get("mainterm"), "$"),
        "subject_areas": values((abstract.get("subject-areas") or {}).get("subject-area"), "$"),
        "references": (((abstract.get("item") or {}).get("bibrecord") or {}).get("tail") or {}).get("bibliography"),
    }, endpoint, quota, data
