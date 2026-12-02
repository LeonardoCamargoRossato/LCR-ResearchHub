"""Share request pacing across runs and live credential checks."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from threading import Lock
from random import uniform
from time import monotonic, time
from urllib.parse import urlsplit

import httpx

from .common import ProviderError, quota_headers
from ..file_store import read_json, write_json

MAX_WAIT = 60


class Gate:
    def __init__(self):
        self.lock = Lock()
        self.next_request = 0.0


def retry_delay(value, fallback):
    if value is None:
        return fallback
    try:
        return max(0, int(value))
    except ValueError:
        try:
            return max(0, (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds())
        except (ValueError, TypeError, OverflowError):
            return fallback


class PacedClient:
    def __init__(self, client, provider, cancel, gate, audit=None, *, deadline=None, backoff_path=None):
        self.client = client
        self.provider = provider
        self.cancel = cancel
        self.gate = gate
        self.audit = audit
        self.deadline = deadline
        self.backoff_path = backoff_path
        self.progress = None

    def observe(self, url, params, response=None):
        if self.progress is not None:
            self.progress["last_http"] = response.status_code if response is not None else None
            self.progress["requests"] = self.progress.get("requests", 0) + 1
        if self.audit is None:
            return
        parts = urlsplit(url)
        path = parts.path
        if parts.netloc == "harvest.aps.org" and path.startswith("/v2/journals/articles/"):
            path = "/v2/journals/articles/{doi}"
        if path.startswith("/api/search/articles/") and parts.netloc == "doaj.org":
            path = "/api/search/articles/{query}"
        if path.startswith("/content/abstract/"):
            kind = path.split("/", 4)[3]
            path = f"/content/abstract/{kind}/{{{kind}}}"
        elif path.endswith("/references"):
            segments = path.split("/")
            if self.provider.name == "Europe PMC":
                path = "/".join([*segments[:-3], "{source}", "{id}", "references"])
            elif self.provider.name == "Semantic Scholar":
                path = "/".join([*segments[:-2], "{paper_id}", "references"])
        endpoint = f"{parts.scheme}://{parts.netloc}{path}"
        view = params.get("view")
        key = f"{endpoint}?view={view}" if view in {"STANDARD", "META_ABS", "FULL", "BASIC", "META"} else endpoint
        entry = self.audit.setdefault(key, {"requests": 0, "statuses": {}, "quota": {}})
        status = str(response.status_code) if response is not None else "network_error"
        entry["requests"] += 1
        entry["statuses"][status] = entry["statuses"].get(status, 0) + 1
        if response is not None:
            entry["quota"].update(quota_headers(response))

    def remaining(self):
        if self.deadline is None:
            return None
        remaining = self.deadline - monotonic()
        if remaining <= 0:
            raise ProviderError("Parcial", "Janela da rodada encerrada.")
        return remaining

    def get(self, url, **kwargs):
        for attempt in range(3):
            while not self.gate.lock.acquire(timeout=0.1):
                self.remaining()
                if self.cancel.is_set():
                    raise ProviderError("Cancelada", "Coleta cancelada.")
            try:
                remaining = self.remaining()
                saved = read_json(self.backoff_path, {}) if self.backoff_path else {}
                blocked_until = saved.get("next_eligible", 0)
                wait = max(0, self.gate.next_request - monotonic(), blocked_until - time())
                if wait > MAX_WAIT or (remaining is not None and wait >= remaining):
                    raise ProviderError("Quota excedida", "Aguarde a janela de disponibilidade do provedor.")
                if self.cancel.wait(wait):
                    raise ProviderError("Cancelada", "Coleta cancelada.")
                remaining = self.remaining()
                request_options = {**kwargs, **({"timeout": min(20, remaining)} if remaining is not None else {})}
                try:
                    response = self.client.get(url, **request_options)
                    self.observe(url, kwargs.get("params") or {}, response)
                except httpx.RequestError:
                    self.observe(url, kwargs.get("params") or {})
                    raise
                finally:
                    self.gate.next_request = monotonic() + self.provider.delay
                quota = quota_headers(response)
                reset = next((value for key, value in quota.items() if key.endswith(("-remaining", "perday-remaining")) and value == "0"), None)
                if response.status_code not in {429, 500, 502, 503, 504} and reset is None:
                    return response
                delay = retry_delay(response.headers.get("Retry-After"), 2 ** attempt + uniform(0, 0.25))
                if reset is not None:
                    reset_value = next((int(value) for key, value in quota.items() if key.endswith("-reset")), None)
                    if reset_value is not None:
                        delay = max(delay, reset_value - time() if reset_value > 1_000_000_000 else reset_value)
                delay = max(self.provider.delay, delay)
                self.gate.next_request = monotonic() + delay
                if self.backoff_path:
                    write_json(self.backoff_path, {"next_eligible": time() + delay})
                if response.status_code == 200 or delay > MAX_WAIT or attempt == 2:
                    return response
            finally:
                self.gate.lock.release()
