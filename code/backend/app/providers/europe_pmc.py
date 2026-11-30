from .common import fetch

URL = "https://www.ebi.ac.uk/EuropePMC/webservices/rest/search"


def page(client, profile, query, offset, size):
    data, quota = fetch(client, URL, {"query": query, "cursorMark": offset, "pageSize": size,
                                     "resultType": "core", "format": "json"}, {})
    return int(data["hitCount"]), data["resultList"]["result"], data.get("nextCursorMark"), quota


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
