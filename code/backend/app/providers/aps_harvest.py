"""APS Harvest metadata lookup by DOI; never downloads full-text payloads."""
import re
from urllib.parse import quote

from .common import fetch

URL = "https://harvest.aps.org/v2/journals/articles"
IDENTIFIER = re.compile(r"10\.1103/[A-Za-z0-9._-]+", re.IGNORECASE)
DIAGNOSTIC = "10.1103/PRXQuantum.1.010306"


def page(client, profile, query, offset, size):
    if not IDENTIFIER.fullmatch(query):
        raise ValueError("DOI APS inválido.")
    headers = {"Accept": "application/vnd.tesseract.article+json"}
    if profile:
        headers["Authorization"] = "Bearer " + profile.api_key.get_secret_value()
    payload, quota = fetch(client, URL + "/" + quote(query, safe="/"), {}, headers)
    raw = payload["data"]
    if not isinstance(raw, dict) or not raw.get("id"):
        raise ValueError("Resposta APS sem registro.")
    return 1, [raw], None, quota


def normalize(raw):
    return {"source_record_id": raw.get("id"), "doi": (raw.get("identifiers") or {}).get("doi"),
            "title": (raw.get("title") or {}).get("value"), "abstract": (raw.get("abstract") or {}).get("value"),
            "authors": raw.get("authors"), "affiliations": raw.get("affiliations"),
            "source_title": (raw.get("journal") or {}).get("name"), "document_type": raw.get("articleType"),
            "publication_date": raw.get("date"), "classification": raw.get("classificationSchemes"),
            "license": raw.get("rights")}
