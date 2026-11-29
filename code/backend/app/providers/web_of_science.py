from datetime import datetime, timezone
from typing import Any
import httpx
from .base import ProviderResult

class WebOfScienceProvider:
    name = "wos"
    base_url = "https://api.clarivate.com/apis/wos-starter/v1/documents"

    def __init__(self, api_key: str, api_mode: str = "starter"):
        self.api_key = api_key
        self.api_mode = api_mode

    def _headers(self) -> dict[str, str]:
        return {"X-ApiKey": self.api_key, "Accept": "application/json"}

    def validate_connection(self) -> dict[str, Any]:
        response = httpx.get(self.base_url, headers=self._headers(), params={"q": 'TS=("naturalistic decision making")', "limit": 1}, timeout=20)
        if response.status_code == 401: raise ValueError("API Key da Web of Science inválida.")
        if response.status_code == 403: raise PermissionError("Acesso Web of Science não autorizado.")
        if response.status_code == 429: raise RuntimeError("Quota Web of Science excedida.")
        response.raise_for_status()
        return {"status": "connected"}

    def search(self, query: str, limit: int = 10) -> ProviderResult:
        limit = max(1, min(int(limit), 100))
        response = httpx.get(self.base_url, headers=self._headers(), params={"q": query, "limit": limit}, timeout=60)
        if response.status_code == 401: raise ValueError("API Key da Web of Science inválida.")
        if response.status_code == 403: raise PermissionError("Permissão Web of Science insuficiente.")
        if response.status_code == 429: raise RuntimeError("Quota Web of Science excedida.")
        response.raise_for_status()
        payload = response.json()
        docs = payload.get("hits", payload.get("records", []))
        records = [self.normalize(item) for item in docs]
        return ProviderResult(self.name, "Web of Science Core Collection", len(records), records, ["Os campos dependem da modalidade Starter ou Expanded."])

    @staticmethod
    def normalize(item: dict[str, Any]) -> dict[str, Any]:
        uid = item.get("uid") or item.get("id")
        title = item.get("title") or item.get("static_data", {}).get("summary", {}).get("titles", {}).get("title", [{}])[0].get("content")
        return {"source_database": "Web of Science", "source_collection": "Web of Science Core Collection", "source_record_id": uid, "title": title, "doi": item.get("doi"), "retrieval_timestamp": datetime.now(timezone.utc).isoformat()}
