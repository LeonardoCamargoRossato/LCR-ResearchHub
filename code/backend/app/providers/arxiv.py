from xml.etree import ElementTree

from .common import fetch_response

URL = "https://export.arxiv.org/api/query"
NS = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom",
      "os": "http://a9.com/-/spec/opensearch/1.1/"}


def page(client, profile, query, offset, size):
    response, quota = fetch_response(client, URL, {"search_query": query, "start": offset,
                                                  "max_results": size}, {"Accept": "application/atom+xml"})
    try:
        root = ElementTree.fromstring(response.content)
        total = int(root.findtext("os:totalResults", namespaces=NS))
    except ElementTree.ParseError:
        raise ValueError("Atom inválido.") from None
    return total, root.findall("atom:entry", NS), offset + size, quota


def normalize(raw):
    def get(tag):
        return raw.findtext(tag, namespaces=NS)

    url = get("atom:id")
    if not url or "/abs/" not in url:
        raise ValueError("Identificador arXiv inválido.")
    authors = raw.findall("atom:author", NS)
    return {"document_type": "preprint", "source_record_id": url.split("/abs/", 1)[1], "source_url": url,
            "doi": get("arxiv:doi"), "title": get("atom:title"), "abstract": get("atom:summary"),
            "publication_date": get("atom:published"), "source_title": get("arxiv:journal_ref"),
            "authors": [a.findtext("atom:name", namespaces=NS) for a in authors],
            "affiliations": [el.text for el in raw.findall("atom:author/arxiv:affiliation", NS)],
            "subject_areas": [el.get("term") for el in raw.findall("atom:category", NS)]}
