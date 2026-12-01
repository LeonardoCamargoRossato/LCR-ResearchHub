"""Share request pacing across runs and live credential checks."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit

import httpx

from .common import ProviderError, quota_headers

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
    def __init__(self, client, provider, cancel, gate, audit=None):
        self.client = client
        self.provider = provider
        self.cancel = cancel
        self.gate = gate
        self.audit = audit

    def observe(self, url, params, response=None):
        if self.audit is None:
            return
        parts = urlsplit(url)
        path = parts.path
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

    def get(self, url, **kwargs):
        for attempt in range(3):
            while not self.gate.lock.acquire(timeout=0.2):
                if self.cancel.is_set():
                    raise ProviderError("Cancelada", "Coleta cancelada.")
            try:
                wait = max(0, self.gate.next_request - monotonic())
                if wait > MAX_WAIT:
                    raise ProviderError("Quota excedida", "Aguarde a janela de disponibilidade do provedor.")
                if self.cancel.wait(wait):
                    raise ProviderError("Cancelada", "Coleta cancelada.")
                try:
                    response = self.client.get(url, **kwargs)
                    self.observe(url, kwargs.get("params") or {}, response)
                except httpx.RequestError:
                    self.observe(url, kwargs.get("params") or {})
                    raise
                finally:
                    self.gate.next_request = monotonic() + self.provider.delay
                if response.status_code not in {429, 500, 502, 503, 504}:
                    return response
                delay = retry_delay(response.headers.get("Retry-After"), 2 ** attempt)
                self.gate.next_request = monotonic() + max(self.provider.delay, delay)
                if delay > MAX_WAIT or attempt == 2:
                    return response
            finally:
                self.gate.lock.release()
