"""Japanese JST Atom metadata search using title terms."""
from xml.etree import ElementTree

from .common import ProviderError, fetch_response

URL = "https://api.jstage.jst.go.jp/searchapi/do"
NS = {"a": "http://www.w3.org/2005/Atom", "o": "http://a9.com/-/spec/opensearch/1.1/",
      "p": "http://prismstandard.org/namespaces/basic/2.0/"}


def page(client, profile, query, offset, size, *, filters=None):
    response, quota = fetch_response(client, URL, {"service": 3, "article": query, "start": offset + 1,
                                                   "count": size, **(filters or {})}, {})
    try:
        root = ElementTree.fromstring(response.content)
    except ElementTree.ParseError:
        raise ProviderError("Resposta incompleta", "J-STAGE retornou XML inesperado.", status=200) from None
    status = root.findtext("a:result/a:status", namespaces=NS)
    message = root.findtext("a:result/a:message", namespaces=NS) or ""
    entries = root.findall("a:entry", NS)
    if "ERR_001" in {status, message} and not any(list(node) for node in entries):
        return 0, [], None, quota
    if "ERR_003" in {status, message}:
        raise ProviderError("Quota excedida", "J-STAGE limitou acessos simultâneos.", status=200, quota=quota)
    if status != "0" and "WARN_002" not in {status, message}:
        raise ProviderError("Resposta incompleta", "J-STAGE retornou código interno inesperado.", status=200)
    count = int(root.findtext("o:totalResults", namespaces=NS))
    return count, [node for node in entries if list(node)], offset + size, quota


def normalize(raw):
    def field(path):
        return raw.findtext(path, namespaces=NS) or None

    authors = raw.findall("a:author/a:en/a:name", NS) or raw.findall("a:author/a:ja/a:name", NS)
    return {"source_record_id": field("a:id"), "doi": field("p:doi"),
            "title": field("a:article_title/a:en") or field("a:article_title/a:ja"),
            "authors": [name.text for name in authors], "source_title": field("a:material_title/a:en") or field("a:material_title/a:ja"),
            "publication_year": field("a:pubyear"), "issn": field("p:issn"), "eissn": field("p:eIssn"),
            "source_url": field("a:id")}
