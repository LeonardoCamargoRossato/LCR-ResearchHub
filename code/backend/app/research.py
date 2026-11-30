import json
import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from threading import Event, RLock, Thread
from typing import Literal
from uuid import UUID, uuid4
from urllib.parse import quote

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import AliasChoices, BaseModel, Field

from . import connections
from .connections import Provider
from .providers import scopus, wos
from .providers.query import parse, translate
from .providers.registry import ADAPTERS, COLLECTION, DIAGNOSTIC, PROVIDERS, initial_offset
from .providers.transport import Gate, PacedClient
from .providers.common import ProviderError

router = APIRouter(prefix="/api/research")
GATES = {p: Gate() for p in PROVIDERS}
POOL = ThreadPoolExecutor(max_workers=4)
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
    sources: list[Provider] = Field(min_length=1, max_length=len(PROVIDERS))
    genericExpression: str = Field(default="", max_length=12000, validation_alias=AliasChoices("genericExpression", "generic_expression"))
    scopusQuery: str = Field(default="", max_length=12000, validation_alias=AliasChoices("scopusQuery", "scopus_query"))
    webOfScienceQuery: str = Field(default="", max_length=12000, validation_alias=AliasChoices("webOfScienceQuery", "web_of_science_query"))
    mode: Literal["test", "custom", "full"] = "test"
    limit: int = Field(default=10, ge=1, le=100000)
    authorize_retention: bool = False
    overrides: dict[Provider, str] = Field(default_factory=dict)
    project_id: UUID | None = None
    question_id: UUID | None = None
    folder_id: UUID | None = None




def query_for(item, provider):
    if item["mode"] == "test":
        return DIAGNOSTIC[provider]
    legacy = {"scopus": "scopusQuery", "wos": "webOfScienceQuery"}
    custom = item.get("overrides", {}).get(provider, item.get(legacy.get(provider)))
    if custom and custom.strip():
        if len(custom) > 12000:
            raise ValueError("Equação nativa excede o limite.")
        return custom.strip()
    return translate(parse(item["genericExpression"]), provider)


class Conversion(BaseModel):
    expression: str = Field(min_length=1, max_length=12000)
    providers: list[Provider] = Field(min_length=1, max_length=len(PROVIDERS))


@router.post("/convert")
def convert(payload: Conversion):
    try:
        tree = parse(payload.expression)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    result = {}
    for provider in dict.fromkeys(payload.providers):
        try:
            result[provider] = {"query": translate(tree, provider), "adapter_version": "1"}
        except ValueError as error:
            result[provider] = {"query": None, "limitation": str(error), "adapter_version": "1"}
    return {"original": payload.expression, "providers": result}


def db():
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    connection = sqlite3.connect(DATA / "history.sqlite3", timeout=15)
    connection.execute("CREATE TABLE IF NOT EXISTS research (id TEXT PRIMARY KEY, data TEXT NOT NULL)")
    connection.execute("CREATE TABLE IF NOT EXISTS projects (id TEXT PRIMARY KEY, name TEXT NOT NULL)")
    connection.execute("CREATE TABLE IF NOT EXISTS questions (id TEXT PRIMARY KEY, project_id TEXT NOT NULL, name TEXT NOT NULL)")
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
    from .projects import scope
    labels = scope(draft.project_id, draft.question_id)
    data = draft.model_dump(mode="json", exclude={"folder_id"})
    data["sources"] = [p for p in ADAPTERS if p in draft.sources]
    for provider in data["sources"]:
        try:
            query_for(data, provider)
        except ValueError as error:
            raise HTTPException(422, f"{PROVIDERS[provider].name}: {error}") from None
    if draft.folder_id:
        from .exports import DESTINATIONS
        if str(draft.folder_id) not in DESTINATIONS:
            raise HTTPException(409, "Escolha a pasta novamente.")
    item = {**data, **labels, "id": str(uuid4()), "createdAt": now(),
            "status": "preparada", "progress": {}, "exports": [], "version": "1.2.0"}
    item["equation_id"] = item["id"]
    if draft.folder_id:
        from .exports import DESTINATIONS
        path, identity = DESTINATIONS[str(draft.folder_id)]
        item["destination"] = {"path": str(path), "identity": identity}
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
            paced = PacedClient(client, PROVIDERS[provider], Event(), GATES[provider])
            total, batch, _, quota = ADAPTERS[provider].page(
                paced, profile, DIAGNOSTIC[provider], 0 if provider == "scopus" else initial_offset(provider), 1)
            if total < 0 or not isinstance(batch, list):
                raise ValueError("Resposta inválida.")
        limited = provider == "scopus" or (provider == "wos" and profile.mode == "starter")
        return {"state": "Conectado com limitações" if limited else "Conectado",
                "found": total, "quota": quota, "collection": COLLECTION[provider],
                "message": "Consulta de diagnóstico aceita. Campos dependem da licença."}
    except ProviderError as error:
        return {"state": error.state, "message": str(error)}
    except (KeyError, ValueError, TypeError, AttributeError, IndexError, OverflowError):
        return {"state": "Serviço indisponível", "message": "Formato de resposta inesperado."}


connections.validator = validate


def collect(client, item, provider, profile, progress, cancel, output):
    adapter = ADAPTERS[provider]
    query = progress["query"]
    seen = set()
    seen_cursors = {"*"}
    use_cursor = provider == "scopus"
    maximum = 10 if item["mode"] == "test" else item["limit"] if item["mode"] == "custom" else None
    offset = initial_offset(provider)
    size = min(50, 10 if item["mode"] == "test" else item["limit"] if item["mode"] == "custom" else 50)
    progress["state"] = "Enviando equação"
    save(item)
    total, estimated, next_offset, batch = 0, False, None, []
    while not cancel.is_set():
        try:
            total, batch, next_offset, quota = adapter.page(client, profile, query, offset, size)
        except ProviderError as error:
            if use_cursor and offset == "*" and error.state in {"Permissão insuficiente", "Consulta recusada"}:
                use_cursor = False
                offset = 0
                progress["limitations"].append("Paginação por cursor indisponível. Usando o limite de 5.000 posições.")
                continue
            raise
        if total < 0 or not isinstance(batch, list):
            raise ValueError("Resposta inválida.")
        cap = PROVIDERS[provider].cap
        if provider == "scopus" and not use_cursor:
            cap = 5000
        elif provider == "wos" and profile.mode == "starter":
            cap = 100000
        estimated = provider == "semantic_scholar"
        requested = min(total, maximum) if maximum is not None and not estimated else maximum if estimated else total
        target = requested if cap is None else min(cap, requested) if requested is not None else cap
        progress.update(found=total, found_estimated=estimated, requested=requested, target=target, quota=quota,
                        state="Recuperando registros")
        if cap is not None and total > cap and (maximum is None or maximum > cap):
            message = f"Limite de paginação do provedor: {cap}."
            if message not in progress["limitations"]:
                progress["limitations"].append(message)
        if maximum is not None and (total > maximum or estimated):
            message = f"Limite solicitado para esta coleta: {maximum}."
            if message not in progress["limitations"]:
                progress["limitations"].append(message)
        save(item)
        previous_count = len(output)
        for raw in batch:
            if cancel.is_set() or (target is not None and len(output) >= target):
                break
            record = adapter.normalize(raw)
            identifier = record.get("source_record_id")
            if not identifier or identifier in seen:
                continue
            seen.add(identifier)
            record.update(source_database=PROVIDERS[provider].name, provider=provider,
                          source_collection=COLLECTION[provider], research_id=item["id"], equation_id=item.get("equation_id", item["id"]), retrieval_timestamp=now())
            if record.get("doi"):
                record["doi_url"] = "https://doi.org/" + quote(record["doi"], safe="/")
            if (profile and profile.allow_enrichment and (provider == "scopus" or (provider == "wos" and profile.mode == "expanded"))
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
        save(item)
        if batch and target != 0 and len(output) == previous_count:
            raise ProviderError("Resposta incompleta", "A página não trouxe novos identificadores.")
        if ((target is not None and len(output) >= target) or not batch or next_offset is None
                or (next_offset == offset and provider != "crossref")):
            break
        if isinstance(next_offset, int) and next_offset >= (min(total, cap) if cap is not None else total):
            break
        if isinstance(next_offset, str) and next_offset in seen_cursors and provider != "crossref":
            break
        if isinstance(next_offset, str):
            seen_cursors.add(next_offset)
        offset = next_offset
    if cancel.is_set():
        return "Cancelada"
    if maximum is not None and len(output) >= maximum:
        progress["coverage"] = "limitada" if estimated or total > maximum else "integral"
        return "Concluída"
    if (not estimated and len(output) < total) or (estimated and next_offset is not None):
        progress["limitations"].append("A coleta terminou antes de confirmar a recuperação integral.")
        return "Parcial"
    progress["coverage"] = "cursor_esgotado" if estimated else "integral"
    return "Concluída"


def collect_provider(item, provider, profile, cancel):
    from .exports import FIELDS
    output = []
    progress = item["progress"][provider]
    progress["startedAt"] = now()
    missing = profile is None and PROVIDERS[provider].authentication not in {"none", "optional key"}
    if provider == "wos" and profile:
        progress["profile_mode"] = profile.mode
    if provider == "wos" and profile and profile.mode == "starter":
        progress["limitations"].append("Starter fornece metadados básicos conforme o plano.")
    if provider in {"scopus", "wos"} and profile and not profile.allow_enrichment:
        progress["limitations"].append("Enriquecimento de metadados desativado no perfil.")
    try:
        if cancel.is_set():
            progress["state"] = "Cancelada"
        elif missing:
            progress["state"] = "Não configurado"
            progress["limitations"].append("Configure as credenciais deste provedor.")
        else:
            with httpx.Client(timeout=20, trust_env=False) as client:
                paced = PacedClient(client, PROVIDERS[provider], cancel, GATES[provider])
                progress["consulted"] = True
                progress["state"] = collect(paced, item, provider, profile, progress, cancel, output)
    except ProviderError as error:
        progress["state"] = error.state
        progress["limitations"].append(str(error))
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError):
        progress["state"] = "Resposta incompleta"
        progress["limitations"].append("Formato de resposta inesperado.")
    progress["finishedAt"] = now()
    progress["unavailable"] = [field for field in FIELDS if not any(
        record.get(field) not in (None, [], "") for record in output)]
    save(item)
    return output


def worker(item, credentials, cancel):
    research_id = item["id"]
    collected = {}
    try:
        futures = {p: POOL.submit(collect_provider, item, p, credentials[p], cancel) for p in item["sources"]}
        for provider, future in futures.items():
            try:
                collected[provider] = future.result()
            except Exception:
                item["progress"][provider]["state"] = "Resposta incompleta"
                item["progress"][provider]["limitations"].append("Erro interno durante a coleta.")
        states = [p["state"] for p in item["progress"].values()]
        item["status"] = ("cancelada" if cancel.is_set() else "concluída" if all(s == "Concluída" for s in states)
                          else "parcial" if any(collected.values()) or "Concluída" in states else "falhou")
        from .exports import persist_run, save_run_to_destination
        item["finishedAt"] = now()
        persist_run(item, collected)
        if item.get("destination"):
            try:
                save_run_to_destination(item)
            except (OSError, HTTPException, RuntimeError):
                item["storage_error"] = "A pasta autorizada está indisponível. Os downloads locais foram preservados."
    except (OSError, ValueError, RuntimeError):
        item["status"] = "interrompida"
        item["storage_error"] = "Falha ao persistir a execução."
    finally:
        with lock:
            if item["status"] == "executando":
                item["status"] = "interrompida"
            item.setdefault("finishedAt", now())
            if "artifacts" not in item:
                records[research_id] = collected
            try:
                save(item)
            finally:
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
            raise HTTPException(409, "Confirme que seu acesso autoriza coleta, retenção local e exportação.")
        credentials = {p: connections.profile_for(p) for p in item["sources"]}

        cancel = Event()
        try:
            queries = {p: query_for(item, p) for p in item["sources"]}
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
        item["progress"] = {p: {"state": "Aguardando execução", "found": None, "requested": None,
                               "recovered": 0, "exported": 0, "query": queries[p],
                               "collection": COLLECTION[p], "adapter_version": "1", "limitations": []} for p in item["sources"]}
        item.update(status="executando", startedAt=now(), execution_id=item["id"])
        save(item)
        jobs[item["id"]] = cancel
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


@router.post("/{research_id}/retry", status_code=202)
def retry(research_id: UUID):
    return repeat_run(research_id, failed_only=True)


@router.post("/{research_id}/repeat", status_code=202)
def repeat(research_id: UUID):
    return repeat_run(research_id, failed_only=False)


def repeat_run(research_id, failed_only):
    with lock:
        original = load(research_id)
        if str(research_id) in jobs or not original.get("progress"):
            raise HTTPException(409, "Aguarde o término da primeira execução.")
        providers = [p for p, progress in original["progress"].items()
                     if not failed_only or progress["state"] != "Concluída"]
        if not providers:
            raise HTTPException(409, "Nenhum provedor precisa ser reexecutado.")
        item = {key: value for key, value in original.items() if key not in {
            "artifacts", "destination", "storage_error", "startedAt", "finishedAt", "execution_id"}}
        if original.get("destination"):
            item["destination"] = original["destination"]
        item.update(id=str(uuid4()), createdAt=now(), status="preparada", sources=providers,
                    equation_id=original.get("equation_id", original["id"]),
                    retry_of=original["id"], exports=[], progress={})
        save(item)
        return run(UUID(item["id"]))
