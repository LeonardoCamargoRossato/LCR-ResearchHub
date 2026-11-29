import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from threading import Event, RLock, Thread
from typing import Literal
from uuid import UUID, uuid4
from urllib.parse import quote

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator

from . import connections
from .connections import Provider
from .providers import scopus, wos
from .providers.common import COLLECTION, DIAGNOSTIC, ProviderError

router = APIRouter(prefix="/api/research")
ADAPTERS = {"scopus": scopus, "wos": wos}
DATA = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "lcr-research-hub"
lock = RLock()
jobs = {}
records = {}


def now():
    return datetime.now(timezone.utc).isoformat()


class Research(BaseModel):
    name: str = Field(min_length=1, max_length=240)
    question: str = Field(min_length=1, max_length=12000)
    methodology: Literal["cienciometrica"] = "cienciometrica"
    keywords: list[str] = Field(default_factory=list, max_length=200)
    sources: list[Provider] = Field(min_length=1, max_length=2)
    genericExpression: str = Field(default="", max_length=12000)
    scopusQuery: str = Field(default="", max_length=12000)
    webOfScienceQuery: str = Field(default="", max_length=12000)
    mode: Literal["test", "custom", "full"] = "test"
    limit: int = Field(default=10, ge=1, le=100000)
    authorize_retention: bool = False

    @model_validator(mode="after")
    def check_queries(self):
        if self.mode != "test" and any(not query_for(self.model_dump(), p).strip() for p in self.sources):
            raise ValueError("Confirme a equação de cada base selecionada.")
        self.sources = [p for p in ADAPTERS if p in self.sources]
        return self


def query_for(item, provider):
    return DIAGNOSTIC[provider] if item["mode"] == "test" else item[
        "scopusQuery" if provider == "scopus" else "webOfScienceQuery"
    ]


def db():
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    connection = sqlite3.connect(DATA / "history.sqlite3", timeout=15)
    connection.execute("CREATE TABLE IF NOT EXISTS research (id TEXT PRIMARY KEY, data TEXT NOT NULL)")
    return connection


def save(item):
    with lock, closing(db()) as conn, conn:
        conn.execute("INSERT OR REPLACE INTO research VALUES (?, ?)", (item["id"], json.dumps(item, ensure_ascii=False)))


def load(research_id):
    with lock, closing(db()) as conn:
        row = conn.execute("SELECT data FROM research WHERE id=?", (str(research_id),)).fetchone()
        if row is None:
            raise HTTPException(404, "Pesquisa indisponível.")
        item = json.loads(row[0])
        if item["status"] == "executando" and str(research_id) not in jobs:
            item["status"] = "interrompida"
        return item


@router.post("")
def create(draft: Research):
    item = {**draft.model_dump(), "id": str(uuid4()), "createdAt": now(),
            "status": "preparada", "progress": {}, "exports": [], "version": "1.2.0"}
    save(item)
    return item


@router.get("")
def history():
    with lock, closing(db()) as conn:
        ids = conn.execute("SELECT id FROM research ORDER BY rowid DESC").fetchall()
        return sorted((load(row[0]) for row in ids), key=lambda item: item["createdAt"], reverse=True)


@router.get("/{research_id}")
@router.get("/{research_id}/progress")
def get(research_id: UUID):
    return load(research_id)


def validate(provider, profile):
    try:
        with httpx.Client(timeout=20, trust_env=False) as client:
            total, _, _, quota = ADAPTERS[provider].page(client, profile, DIAGNOSTIC[provider], 0, 1)
        limited = provider == "scopus" or profile.mode == "starter"
        return {"state": "Conectado com limitações" if limited else "Conectado",
                "found": total, "quota": quota, "collection": COLLECTION[provider],
                "message": "Consulta de diagnóstico aceita. Campos dependem da licença."}
    except ProviderError as error:
        return {"state": error.state, "message": str(error)}
    except (KeyError, ValueError, TypeError, AttributeError):
        return {"state": "Serviço indisponível", "message": "Formato de resposta inesperado."}


connections.validator = validate


def collect(client, item, provider, profile, progress, cancel, output):
    adapter = ADAPTERS[provider]
    query = progress["query"]
    seen = set()
    seen_cursors = {"*"}
    use_cursor = provider == "scopus"
    offset = "*" if use_cursor else 0
    size = min(50, 10 if item["mode"] == "test" else item["limit"] if item["mode"] == "custom" else 50)
    progress["state"] = "Enviando equação"
    save(item)
    while not cancel.is_set():
        try:
            total, batch, next_offset, quota = adapter.page(client, profile, query, offset, size)
        except ProviderError as error:
            if offset == "*" and error.state in {"Permissão insuficiente", "Consulta recusada"}:
                use_cursor = False
                offset = 0
                progress["limitations"].append("Paginação por cursor indisponível. Usando o limite de 5.000 posições.")
                continue
            raise
        cap = 5000 if provider == "scopus" and not use_cursor else 100000 if provider == "wos" and profile.mode == "starter" else total
        requested = min(total, 10 if item["mode"] == "test" else item["limit"] if item["mode"] == "custom" else total)
        target = min(requested, cap)
        progress.update(found=total, requested=requested, target=target, quota=quota, state="Recuperando registros")
        if target < requested:
            message = f"Limite de paginação do provedor: {cap}."
            if message not in progress["limitations"]:
                progress["limitations"].append(message)
        save(item)
        for raw in batch:
            if cancel.is_set() or len(output) >= target:
                break
            record = adapter.normalize(raw)
            identifier = record.get("source_record_id")
            if not identifier or identifier in seen:
                continue
            seen.add(identifier)
            record.update(source_database="Scopus" if provider == "scopus" else "Web of Science",
                          source_collection=COLLECTION[provider], research_id=item["id"], retrieval_timestamp=now())
            if record.get("doi"):
                record["doi_url"] = "https://doi.org/" + quote(record["doi"], safe="/")
            if (profile.allow_enrichment and (provider == "scopus" or profile.mode == "expanded")
                    and not progress.get("enrichment_unavailable")):
                progress["state"] = "Recuperando metadados adicionais"
                save(item)
                try:
                    extra = (scopus.enrich(client, profile, record) if provider == "scopus"
                             else wos.enrich(client, profile, record, cancel))
                    record.update({k: v for k, v in extra.items() if v is not None})
                except ProviderError as error:
                    progress["limitations"].append(f"Metadados adicionais: {error}")
                    progress["enrichment_unavailable"] = True
                except (ValueError, TypeError, KeyError, AttributeError):
                    progress["limitations"].append("Formato inesperado nos metadados adicionais.")
                    progress["enrichment_unavailable"] = True
            output.append(record)
            progress["recovered"] = len(output)
        if len(output) >= target or not batch or next_offset is None or next_offset == offset:
            break
        if isinstance(next_offset, int) and next_offset >= min(total, cap):
            break
        if isinstance(next_offset, str) and next_offset in seen_cursors:
            break
        if isinstance(next_offset, str):
            seen_cursors.add(next_offset)
        offset = next_offset
        if cancel.wait(1 if provider == "wos" else 0.12):
            break
    return "Cancelada" if cancel.is_set() else "Parcial" if len(output) < progress.get("requested", 0) else "Concluída"


def worker(item, credentials, cancel):
    research_id = item["id"]
    collected = {}
    try:
        with httpx.Client(timeout=20, trust_env=False) as client:
            for provider in item["sources"]:
                output = collected[provider] = []
                progress = item["progress"][provider]
                profile = credentials[provider]
                progress["startedAt"] = now()
                if provider == "wos" and profile.mode == "starter":
                    progress["limitations"].append("Starter oferece metadados básicos. Resumos, afiliações e conteúdo das referências não são fornecidos pela busca.")
                if provider == "scopus" and not profile.allow_enrichment:
                    progress["limitations"].append("Abstract Retrieval desativada no perfil de acesso.")
                if provider == "wos" and profile.mode == "expanded" and not profile.allow_enrichment:
                    progress["limitations"].append("Recuperação de referências desativada no perfil Expanded.")
                try:
                    progress["state"] = "Cancelada" if cancel.is_set() else collect(client, item, provider, profile, progress, cancel, output)
                except ProviderError as error:
                    progress["state"] = error.state
                    progress["limitations"].append(str(error))
                except (ValueError, TypeError, KeyError, AttributeError):
                    progress["state"] = "Resposta incompleta"
                    progress["limitations"].append("Formato de resposta inesperado.")
                progress["finishedAt"] = now()
                save(item)
        from .exports import FIELDS
        for provider, output in collected.items():
            item["progress"][provider]["unavailable"] = [field for field in FIELDS if not any(
                record.get(field) not in (None, [], "") for record in output
            )]
        states = [p["state"] for p in item["progress"].values()]
        item["status"] = ("cancelada" if cancel.is_set() else "concluída" if all(s == "Concluída" for s in states)
                          else "parcial" if any(collected.values()) or "Concluída" in states else "falhou")
    finally:
        with lock:
            if item["status"] == "executando":
                item["status"] = "interrompida"
            item["finishedAt"] = now()
            records[research_id] = collected
            save(item)
            jobs.pop(research_id, None)


@router.post("/{research_id}/run", status_code=202)
def run(research_id: UUID):
    with lock:
        item = load(research_id)
        if item["id"] in jobs:
            raise HTTPException(409, "Já existe uma coleta nesta pesquisa.")
        if item["status"] != "preparada":
            raise HTTPException(409, "Crie uma nova pesquisa baseada nesta para repetir a coleta.")
        if not item["authorize_retention"]:
            raise HTTPException(409, "Confirme que seu acesso autoriza coleta, retenção temporária e exportação.")
        credentials = {p: connections.profile_for(p) for p in item["sources"]}
        if not all(credentials.values()):
            raise HTTPException(409, "Configure as credenciais das bases selecionadas.")
        cancel = jobs[item["id"]] = Event()
        item["progress"] = {p: {"state": "Aguardando execução", "found": None, "requested": None,
                               "recovered": 0, "exported": 0, "query": query_for(item, p),
                               "collection": COLLECTION[p], "limitations": []} for p in item["sources"]}
        item.update(status="executando", startedAt=now())
        save(item)
        Thread(target=worker, args=(item, credentials, cancel), daemon=True).start()
        return {"id": item["id"]}


@router.post("/{research_id}/cancel")
def cancel(research_id: UUID):
    with lock:
        event = jobs.get(str(research_id))
        if event is None:
            raise HTTPException(409, "Nenhuma coleta em andamento.")
        event.set()
    return {"cancelling": True}
