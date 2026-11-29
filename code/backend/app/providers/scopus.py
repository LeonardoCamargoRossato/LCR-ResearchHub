from datetime import datetime, timezone
from typing import Any
import httpx
from .base import ProviderResult

class ScopusProvider:
    name = "scopus"
    base_url = "https://api.elsevier.com/content/search/scopus"

    def __init__(self, api_key: str, insttoken: str | None = None):
        self.api_key = api_key
        self.insttoken = insttoken

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json", "X-ELS-APIKey": self.api_key}
        if self.insttoken:
            headers["X-ELS-Insttoken"] = self.insttoken
        return headers

    def validate_connection(self) -> dict[str, Any]:
        response = httpx.get(self.base_url, headers=self._headers(), params={"query": 'TITLE-ABS-KEY("naturalistic decision making")', "count": 1}, timeout=20)
        if response.status_code == 401: raise ValueError("Credencial Scopus inválida.")
        if response.status_code == 403: raise PermissionError("Acesso Scopus não autorizado para esta credencial.")
        if response.status_code == 429: raise RuntimeError("Quota Scopus excedida.")
        response.raise_for_status()
        data = response.json()
        return {"status": "connected", "total_found": int(data.get("search-results", {}).get("opensearch:totalResults", 0))}

    def search(self, query: str, limit: int = 10) -> ProviderResult:
        limit = max(1, min(int(limit), 200))
        response = httpx.get(self.base_url, headers=self._headers(), params={"query": query, "count": limit}, timeout=60)
        if response.status_code == 401: raise ValueError("Credencial Scopus inválida.")
        if response.status_code == 403: raise PermissionError("Permissão Scopus insuficiente.")
        if response.status_code == 429: raise RuntimeError("Quota Scopus excedida.")
        response.raise_for_status()
        data = response.json().get("search-results", {})
        records = [self.normalize(item) for item in data.get("entry", [])]
        return ProviderResult(self.name, "Scopus", int(data.get("opensearch:totalResults", 0)), records, [])

    @staticmethod
    def normalize(item: dict[str, Any]) -> dict[str, Any]:
        return {
            "source_database": "Scopus", "source_collection": "Scopus",
            "source_record_id": item.get("eid") or item.get("dc:identifier"),
            "doi": item.get("prism:doi"), "title": item.get("dc:title"),
            "authors": item.get("dc:creator"), "publication_year": item.get("prism:coverDate", "")[:4],
            "source_title": item.get("prism:publicationName"), "document_type": item.get("subtypeDescription"),
            "citation_count": item.get("citedby-count"), "issn": item.get("prism:issn"),
            "doi_url": ("https://doi.org/" + item["prism:doi"]) if item.get("prism:doi") else "",
            "retrieval_timestamp": datetime.now(timezone.utc).isoformat(),
        }
