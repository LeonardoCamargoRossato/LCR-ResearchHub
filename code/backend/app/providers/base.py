from dataclasses import dataclass
from typing import Any, Protocol

@dataclass
class ProviderResult:
    provider: str
    collection: str
    total_found: int
    records: list[dict[str, Any]]
    limitations: list[str]

class ResearchProvider(Protocol):
    name: str
    def validate_connection(self) -> dict[str, Any]: ...
    def search(self, query: str, limit: int = 10) -> ProviderResult: ...
