from app.providers.scopus import ScopusProvider

class Response:
    headers = {"content-type": "application/json"}
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self._payload = payload or {}
    def json(self): return self._payload
    def raise_for_status(self): return None

def test_abstract_credential_rejection(monkeypatch):
    monkeypatch.setattr("app.providers.scopus.httpx.get", lambda *args, **kwargs: Response(403))
    result = ScopusProvider("key").retrieve_abstract("10.1000/test")
    assert result["status"] == "credential_rejected"
    assert result["http_status"] == 403

def test_abstract_retrieval_is_counted(monkeypatch):
    payload = {"abstracts-retrieval-response": {"coredata": {"dc:description": "Original abstract"}}}
    monkeypatch.setattr("app.providers.scopus.httpx.get", lambda *args, **kwargs: Response(200, payload))
    records, stats = ScopusProvider("key").enrich_records([{"doi":"10.1000/test","abstract":""}])
    assert records[0]["abstract"] == "Original abstract"
    assert stats["additional_abstracts"] == 1
