"""Acquire the PubMed records returned by NCBI ESearch and EFetch."""
from xml.etree import ElementTree

from .common import ProviderError, fetch, fetch_response

URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


def page(client, profile, query, offset, size):
    params = {"db": "pubmed", "tool": "lcr-research-hub"}
    if profile:
        params["api_key"] = profile.api_key.get_secret_value()
    data, quota = fetch(client, URL + "/esearch.fcgi",
                        {**params, "term": query, "retstart": offset, "retmax": size, "retmode": "json"}, {})
    result = data["esearchresult"]
    ids = result["idlist"]
    if not ids:
        return int(result["count"]), [], None, quota
    response, fetch_quota = fetch_response(client, URL + "/efetch.fcgi",
                                          {**params, "id": ",".join(ids), "retmode": "xml"}, {})
    try:
        root = ElementTree.fromstring(response.content)
        if root.tag != "PubmedArticleSet":
            raise ValueError()
    except (ElementTree.ParseError, ValueError):
        raise ProviderError("Resposta incompleta", "EFetch retornou XML inesperado.", status=200) from None
    articles = [item for item in root if item.tag in {"PubmedArticle", "PubmedBookArticle"}]
    return int(result["count"]), articles, offset + len(ids), fetch_quota or quota


def normalize(raw):
    def text(path):
        element = raw.find(path)
        return "".join(element.itertext()) if element is not None else None

    article = "MedlineCitation/Article" if raw.tag == "PubmedArticle" else "BookDocument"
    id_prefix = "PubmedData" if raw.tag == "PubmedArticle" else "PubmedBookData"
    pmid = text(".//PMID")
    return {
        "source_record_id": pmid,
        "doi": text(f"{id_prefix}/ArticleIdList/ArticleId[@IdType='doi']") or text(f"{article}/ELocationID[@EIdType='doi']"),
        "title": text(f"{article}/ArticleTitle"),
        "abstract": [dict(label=e.get("Label"), text="".join(e.itertext()))
                     for e in raw.findall(f"{article}/Abstract/AbstractText")] or None,
        "authors": [ElementTree.tostring(e, encoding="unicode") for e in raw.findall(f"{article}/AuthorList/Author")] or None,
        "affiliations": [e.text for e in raw.findall(f"{article}/AuthorList/Author/AffiliationInfo/Affiliation")] or None,
        "publication_year": text(f"{article}/Journal/JournalIssue/PubDate/Year"),
        "source_title": text(f"{article}/Journal/Title"),
        "issn": text(f"{article}/Journal/ISSN"),
        "author_keywords": [e.text for e in raw.findall(".//KeywordList/Keyword")] or None,
        "indexed_keywords": [e.text for e in raw.findall(".//MeshHeadingList/MeshHeading/DescriptorName")] or None,
        "document_type": [e.text for e in raw.findall(f"{article}/PublicationTypeList/PublicationType")] or None,
        "language": text(f"{article}/Language"),
        "references": [ElementTree.tostring(e, encoding="unicode") for e in raw.findall(f"{id_prefix}/ReferenceList")] or None,
        "source_url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else None,
    }
