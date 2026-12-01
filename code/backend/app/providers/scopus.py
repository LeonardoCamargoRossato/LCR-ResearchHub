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

    def retrieve_abstract(self, doi: str, view: str = "META_ABS") -> dict[str, Any]:
        """Retrieve additional metadata from Scopus itself; never use alternate providers."""
        url = "https://api.elsevier.com/content/abstract/doi/" + doi
        response = httpx.get(url, headers=self._headers(), params={"view": view}, timeout=30)
        if response.status_code in (401, 403):
            return {"status": "credential_rejected", "http_status": response.status_code, "doi": doi, "endpoint": url, "view": view}
        if response.status_code == 429:
            return {"status": "quota_exceeded", "http_status": response.status_code, "doi": doi, "endpoint": url, "view": view}
        if response.status_code == 404:
            return {"status": "not_found", "http_status": response.status_code, "doi": doi, "endpoint": url, "view": view}
        if response.status_code >= 500:
            return {"status": "provider_error", "http_status": response.status_code, "doi": doi, "endpoint": url, "view": view}
        response.raise_for_status()
        payload = response.json() if "json" in response.headers.get("content-type", "") else {}
        core = payload.get("abstracts-retrieval-response", payload)
        item = core.get("item", {}) if isinstance(core, dict) else {}
        description = core.get("coredata", {}).get("dc:description") or item.get("bibrecord", {}).get("head", {}).get("abstracts", {}).get("abstract", "")
        return {"status": "retrieved" if description else "no_abstract", "http_status": response.status_code, "doi": doi, "endpoint": url, "view": view, "abstract": description, "raw_provider_response": payload}

    def enrich_records(self, records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        stats = {"additional_requests": 0, "additional_abstracts": 0, "without_abstract": 0, "failed_metadata_requests": 0, "views_attempted": ["META_ABS"]}
        enriched = []
        for record in records:
            updated = dict(record)
            doi = updated.get("doi")
            if doi and not updated.get("abstract"):
                stats["additional_requests"] += 1
                outcome = self.retrieve_abstract(doi, "META_ABS")
                updated["abstract_retrieval_endpoint"] = outcome.get("endpoint")
                updated["abstract_retrieval_status"] = outcome.get("status")
                updated["abstract_retrieval_http_status"] = outcome.get("http_status")
                if outcome.get("abstract"):
                    updated["abstract"] = outcome["abstract"]
                    stats["additional_abstracts"] += 1
                elif outcome.get("status") not in {"no_abstract", "not_found"}:
                    stats["failed_metadata_requests"] += 1
            if not updated.get("abstract"):
                stats["without_abstract"] += 1
            enriched.append(updated)
        return enriched, stats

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
            "doi": item.get("prism:doi"), "title": item.get("dc:title"), "abstract": item.get("dc:description"),
            "authors": item.get("dc:creator"), "publication_year": item.get("prism:coverDate", "")[:4],
            "source_title": item.get("prism:publicationName"), "document_type": item.get("subtypeDescription"),
            "citation_count": item.get("citedby-count"), "issn": item.get("prism:issn"),
            "doi_url": ("https://doi.org/" + item["prism:doi"]) if item.get("prism:doi") else "",
            "retrieval_timestamp": datetime.now(timezone.utc).isoformat(),
        }
