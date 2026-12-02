import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from threading import Event, RLock, Thread
from time import monotonic, time
from typing import Literal
from uuid import UUID, uuid4
from urllib.parse import quote
from xml.etree import ElementTree

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import AliasChoices, BaseModel, Field, model_validator

from . import checkpoints, connections, file_store
from .connections import Provider
from .providers import aps_harvest, pubmed, scopus, wos
from .providers.publication import with_restrictions
from .providers.query import adapt, parse
from .providers.registry import ADAPTERS, COLLECTION, DIAGNOSTIC, PROVIDERS, initial_offset
from .providers.transport import Gate, PacedClient
from .providers.common import ProviderError

router = APIRouter(prefix="/api/research")
GATES = {p: Gate() for p in PROVIDERS}
GATES["springer_oa"] = GATES["springer_nature"]
POOL = ThreadPoolExecutor(max_workers=4)
DATA = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "lcr-research-hub"
lock = RLock()
jobs = {}
records = {}


def now():
    return datetime.now(timezone.utc).isoformat()


def backoff_path(provider):
    group = "springer_nature" if provider == "springer_oa" else provider
    return DATA / "backoff" / (group + ".json")


def backoff_at(provider):
    return file_store.read_json(backoff_path(provider), {}).get("next_eligible", 0)


def report_workbooks(item):
    try:
        checkpoints.project_reports(DATA, json.loads(json.dumps(item)))
    except (OSError, RuntimeError, ValueError):
        item["storage_error"] = "A pasta autorizada está indisponível. Os downloads locais foram preservados."


class PublicationOptions(BaseModel):
    journal_articles_only: bool = True
    publication_start: int | None = Field(default=None, ge=1000, le=2999)
    publication_end: int | None = Field(default=None, ge=1000, le=2999)
    journal_issn: str | None = Field(default=None, pattern=r"^[0-9]{4}-[0-9]{3}[0-9Xx]$")

    @model_validator(mode="after")
    def ordered_years(self):
        if self.publication_start and self.publication_end and self.publication_start > self.publication_end:
            raise ValueError("Intervalo de publicação inválido.")
        return self


def publication_plan(provider, item):
    return with_restrictions(provider, item.get("journal_articles_only", False),
                             item.get("publication_start"), item.get("publication_end"), item.get("journal_issn"))


def query_mode(provider, query, warning):
    if not query:
        return "unsupported_query"
    if provider == "aps_harvest":
        return "metadata_retrieval"
    if warning or provider == "crossref":
        return "approximate_search"
    return "boolean_unverified"


class Research(PublicationOptions):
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
    preserve_raw: bool = False
    retrieve_references: bool = False
    allow_approximate: bool = False
    overrides: dict[Provider, str] = Field(default_factory=dict)
    project_id: UUID | None = None
    question_id: UUID | None = None
    folder_id: UUID | None = None




def convert_expression(expression, provider):
    identifier = expression.strip().removeprefix("doi:").strip()
    if provider == "aps_harvest":
        if aps_harvest.IDENTIFIER.fullmatch(identifier):
            return identifier, None
        raise ValueError("APS Harvest exige DOI da APS. Busca temática indisponível.")
    return adapt(parse(expression), provider)


def conversion_for(item, provider):
    legacy = {"scopus": "scopusQuery", "wos": "webOfScienceQuery"}
    custom = item.get("overrides", {}).get(provider, item.get(legacy.get(provider)))
    if custom and custom.strip():
        if len(custom) > 12000:
            raise ValueError("Equação nativa excede o limite.")
        return custom.strip(), None
    return convert_expression(item["genericExpression"], provider)


def query_for(item, provider):
    query, limitation = conversion_for(item, provider)
    if limitation and not item.get("allow_approximate"):
        raise ValueError("Confirme as adaptações aproximadas antes de executar.")
    return publication_plan(provider, item).query(query)


class Conversion(PublicationOptions):
    expression: str = Field(min_length=1, max_length=12000)
    providers: list[Provider] = Field(min_length=1, max_length=len(PROVIDERS))


@router.post("/convert")
def convert(payload: Conversion):
    result = {}
    for provider in dict.fromkeys(payload.providers):
        try:
            query, warning = convert_expression(payload.expression, provider)
            publication = publication_plan(provider, payload.model_dump())
            result[provider] = {"query": publication.query(query), "warning": warning, "adapter_version": "4",
                                "publication_filters": publication.describe(), "publication_limitation": publication.limitation,
                                "query_mode": query_mode(provider, query, warning)}
        except ValueError as error:
            result[provider] = {"query": None, "limitation": str(error), "adapter_version": "4", "query_mode": "unsupported_query"}
    return {"original": payload.expression, "providers": result}


def save(item):
    with lock:
        file_store.previous_version(DATA)
        file_store.write_json(file_store.entry(DATA, "research", item["id"]), item)


def load(research_id):
    with lock:
        file_store.previous_version(DATA)
        item = file_store.read_json(file_store.entry(DATA, "research", research_id))
        if item is None:
            raise HTTPException(404, "Pesquisa indisponível.")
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
        if not connections.selectable(provider):
            raise HTTPException(409, f"{PROVIDERS[provider].name}: Valide a recuperação de metadados antes de selecionar esta base.")
        try:
            query_for(data, provider)
        except ValueError as error:
            raise HTTPException(422, f"{PROVIDERS[provider].name}: {error}") from None
    if draft.folder_id:
        from .exports import DESTINATIONS
        if str(draft.folder_id) not in DESTINATIONS:
            raise HTTPException(409, "Escolha a pasta novamente.")
    item = {**data, **labels, "id": str(uuid4()), "createdAt": now(),
            "status": "preparada", "progress": {}, "exports": [], "version": "1.3.0"}
    item["equation_id"] = item["id"]
    if draft.folder_id:
        from .exports import DESTINATIONS
        path, identity = DESTINATIONS[str(draft.folder_id)]
        item["destination"] = {"path": str(path), "identity": identity}
    save(item)
    return item


@router.get("")
def history():
    with lock:
        file_store.previous_version(DATA)
        return sorted((load(item["id"]) for item in file_store.entries(DATA, "research")),
                      key=lambda item: item["createdAt"], reverse=True)


@router.get("/{research_id}")
@router.get("/{research_id}/progress")
def get(research_id: UUID):
    return load(research_id)


def validate(provider, profile):
    try:
        with httpx.Client(timeout=20, trust_env=False) as client:
            paced = PacedClient(client, PROVIDERS[provider], Event(), GATES[provider], backoff_path=backoff_path(provider))
            publication = publication_plan(provider, {"journal_articles_only": True})
            total, batch, _, quota = ADAPTERS[provider].page(
                paced, profile, publication.query(DIAGNOSTIC[provider]),
                0 if provider == "scopus" else initial_offset(provider), 1,
                **({"filters": dict(publication.parameters)} if publication.parameters else {}))
            if total < 0 or not isinstance(batch, list):
                raise ValueError("Resposta inválida.")
            reasons = []
            metadata_validated = False
            sample = {}
            if batch:
                try:
                    sample = ADAPTERS[provider].normalize(batch[0])
                    metadata_validated = bool(sample.get("title") or sample.get("doi") or sample.get("abstract"))
                    if not metadata_validated:
                        reasons.append("A API respondeu, mas a amostra não continha título, DOI ou resumo.")
                except (ValueError, AttributeError, TypeError, KeyError, IndexError):
                    reasons.append("A API respondeu, mas a amostra de metadados não pôde ser interpretada.")
            else:
                reasons.append("A consulta de diagnóstico não retornou metadados.")
            if provider == "scopus":
                if not profile.allow_enrichment:
                    reasons.append("A busca funcionou. A recuperação de resumos está desativada no perfil.")
                elif not batch:
                    reasons.append("A busca funcionou, mas não retornou um registro para testar os resumos.")
                else:
                    record = scopus.normalize(batch[0])
                    views = ["META_ABS", "FULL"] if profile.scopus_full else ["META_ABS"]
                    for view in views:
                        try:
                            fields, endpoint, _, _ = scopus.detail(paced, profile, record, view)
                            if endpoint is None:
                                reasons.append("A busca funcionou, mas o registro não tem DOI nem EID utilizável.")
                                break
                            if not has_value(fields.get("abstract")):
                                reasons.append(f"{view}: A amostra não contém resumo.")
                        except ProviderError as error:
                            reasons.append(f"{view}: {error}")
                            if error.status in {401, 403, 429}:
                                break
                        except (AttributeError, KeyError, TypeError, ValueError):
                            reasons.append(f"{view}: Formato de resposta inesperado.")
            elif provider == "wos":
                if profile.mode == "starter":
                    reasons.append("Starter fornece metadados básicos conforme o plano.")
                elif not has_value(sample.get("abstract")):
                    reasons.append("Expanded respondeu, mas a amostra não contém resumo.")
                if profile.mode == "expanded" and profile.allow_enrichment:
                    identifier = batch[0].get("UID") if batch and isinstance(batch[0], dict) else None
                    if identifier:
                        try:
                            wos.reference_page(paced, profile, identifier, 1, 1)
                        except ProviderError as error:
                            reasons.append(f"Referências: {error}")
                        except (AttributeError, KeyError, TypeError, ValueError):
                            reasons.append("Referências: Formato de resposta inesperado.")
                    else:
                        reasons.append("A busca Expanded funcionou. O endpoint de referências não foi testado.")
        return {"state": "Conectado com limitações" if reasons else "Conectado",
                "found": total, "quota": quota, "collection": COLLECTION[provider], "reasons": reasons,
                "authentication_verified": profile is not None,
                "metadata_validated": metadata_validated,
                "message": "Consulta de diagnóstico aceita. Campos dependem da licença."}
    except ProviderError as error:
        return {"state": error.state, "message": str(error), "quota": error.quota}
    except (KeyError, ValueError, TypeError, AttributeError, IndexError, OverflowError):
        return {"state": "Serviço indisponível", "message": "Formato de resposta inesperado."}


connections.validator = validate


def collect(client, item, provider, profile, progress, cancel, output):
    adapter = ADAPTERS[provider]
    query = progress["query"]
    persistent = item.get("version") == "1.3.0"
    checkpoints_saved = checkpoints.pages(DATA, item, provider) if persistent else []
    seen_cursors = {"*"} | {entry["cursor"] for entry in checkpoints_saved if isinstance(entry["cursor"], str)}
    use_cursor = provider == "scopus" and (not checkpoints_saved or isinstance(checkpoints_saved[-1]["cursor"], str))
    maximum = 10 if item["mode"] == "test" else item["limit"] if item["mode"] == "custom" else None
    offset = initial_offset(provider)
    if checkpoints_saved:
        last = checkpoints_saved[-1]
        if last["terminal"]:
            return "Concluída"
        if last["next"] is None:
            progress["cannot_resume"] = True
            return "Parcial"
        offset = last["next"]
    parameters = publication_plan(provider, item).parameters
    options = {"filters": dict(parameters)} if parameters else {}
    size = min(50, 10 if item["mode"] == "test" else item["limit"] if item["mode"] == "custom" else 50)
    progress["state"] = "Enviando equação"
    save(item)
    total, estimated, next_offset, planned_complete = 0, False, None, False
    while not cancel.is_set():
        try:
            total, batch, next_offset, quota = adapter.page(client, profile, query, offset, size, **options)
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
        new_rows = []
        for raw in batch:
            if target is not None and len(output) + len(new_rows) >= target:
                break
            new_rows.append(acquire_record(client, item, provider, profile, progress, cancel, raw))
        output.extend(new_rows)
        progress["recovered"] = len(output)
        timed_out = quota.get("openalex_timed_out") == "true"
        repeating = isinstance(next_offset, str) and next_offset in seen_cursors and provider != "crossref"
        offset_stopped = next_offset == offset and provider != "crossref"
        position_end = isinstance(next_offset, int) and next_offset >= (min(total, cap) if cap is not None else total)
        planned_complete = not timed_out and (requested is not None and len(output) >= requested
                                              or estimated and next_offset is None)
        if persistent and (new_rows or planned_complete):
            sequence = len(checkpoints_saved)
            continuation = None if repeating or offset_stopped or position_end or timed_out else next_offset
            progress.update(saved=len(output), next_cursor=continuation)
            checkpoints.commit(DATA, item, provider, sequence, offset, continuation, new_rows, progress, planned_complete)
            checkpoints_saved.append({"cursor": offset})
            with lock:
                try:
                    checkpoints.project_provider(DATA, item, provider, output)
                except (OSError, RuntimeError, ValueError):
                    item["storage_error"] = "A pasta autorizada está indisponível. Os downloads locais foram preservados."
                report_workbooks(item)
        save(item)
        if timed_out or planned_complete or (target is not None and len(output) >= target) or not batch:
            break
        if next_offset is None or repeating or offset_stopped or position_end:
            break
        if isinstance(next_offset, str):
            seen_cursors.add(next_offset)
        offset = next_offset
    if cancel.is_set() and not (persistent and checkpoints_saved and planned_complete):
        return "Cancelada"
    if progress.get("quota", {}).get("openalex_timed_out") == "true":
        progress["limitations"].append("A busca OpenAlex excedeu o tempo e retornou resultados parciais.")
        return "Parcial"
    if maximum is not None and len(output) >= maximum:
        progress["coverage"] = "limitada" if estimated or total > maximum else "integral"
        return "Concluída"
    if (not estimated and len(output) < total) or (estimated and next_offset is not None):
        progress["limitations"].append("A coleta terminou antes de confirmar a recuperação integral.")
        return "Parcial"
    progress["coverage"] = "cursor_esgotado" if estimated else "integral"
    return "Concluída"


ACQUISITION_FIELDS = ("doi", "abstract", "title", "authors", "publication_year", "source_title",
                      "author_keywords", "indexed_keywords", "affiliations", "citation_count", "references")


def has_value(value):
    return value is not None and value != [] and value != {} and (not isinstance(value, str) or bool(value.strip()))


def original_payload(raw):
    if isinstance(raw, ElementTree.Element):
        return ElementTree.tostring(raw, encoding="unicode")
    return raw


def acquire_record(client, item, provider, profile, progress, cancel, raw):
    adapter = ADAPTERS[provider]
    stats = progress["acquisition"]
    try:
        record = adapter.normalize(raw)
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError):
        record = {"acquisition_status": "normalization_failed"}
        stats["normalization_failures"] += 1
    record.setdefault("acquisition_status", "retrieved")
    endpoint = adapter.URL
    if provider == "scopus":
        endpoint += "/search/scopus?view=STANDARD"
    elif provider == "wos":
        endpoint += "/apis/wos-starter/v1/documents" if profile.mode == "starter" else "/api/wos"
    elif provider == "pubmed":
        endpoint = pubmed.URL + "/efetch.fcgi"
    record["record_retrieval_endpoint"] = endpoint
    record.update(source_database=PROVIDERS[provider].name, provider=provider,
                  source_collection=COLLECTION[provider], research_id=item["id"],
                  equation_id=item.get("equation_id", item["id"]), retrieval_timestamp=now())
    if item.get("preserve_raw"):
        record["original_api_record"] = original_payload(raw)
    if isinstance(record.get("doi"), str) and record["doi"]:
        doi = record["doi"]
        record["doi_url"] = doi if doi.startswith("https://doi.org/") else "https://doi.org/" + quote(doi, safe="/")
    initial = has_value(record.get("abstract"))
    if initial:
        record["abstract_retrieval_endpoint"] = endpoint
        if provider == "openalex":
            record["metadata_provenance"] = {"abstract": endpoint + "#abstract_inverted_index"}
            record["abstract_representation"] = "reconstructed_from_inverted_index"
    acquire_details(client, item, provider, profile, progress, cancel, record)
    record["abstract_origin"] = "initial" if initial else "same_provider_detail" if has_value(record.get("abstract")) else "missing"
    stats["abstract_" + record["abstract_origin"]] += 1
    stats["with_doi" if has_value(record.get("doi")) else "without_doi"] += 1
    if has_value(record.get("author_keywords")) or has_value(record.get("indexed_keywords")):
        stats["with_keywords"] = stats.get("with_keywords", 0) + 1
    record_missing(record)
    return record


def record_missing(record):
    record["missing_fields"] = [key for key in ACQUISITION_FIELDS if not has_value(record.get(key))]
    date = record.get("publication_date")
    if isinstance(date, str) and date[:4].isdigit() and "publication_year" in record["missing_fields"]:
        record["missing_fields"].remove("publication_year")


def acquire_details(client, item, provider, profile, progress, cancel, record):
    adapter = ADAPTERS[provider]
    scopus_allowed = provider == "scopus" and profile and profile.allow_enrichment
    wos_allowed = provider == "wos" and profile and profile.allow_enrichment and profile.mode == "expanded"
    references_allowed = provider in {"europe_pmc", "semantic_scholar"} and item.get("retrieve_references")
    detail_allowed = scopus_allowed or wos_allowed or references_allowed
    if not detail_allowed:
        record.pop("details_pending", None)
        return
    if cancel.is_set() or progress.get("transient_detail_block"):
        record["details_pending"] = True
        return
    if not progress.get("enrichment_unavailable"):
        record.pop("details_pending", None)
        record.pop("metadata_status", None)
        try:
            if scopus_allowed:
                obtain_scopus_detail(client, profile, record, progress, item.get("preserve_raw"))
            elif references_allowed and record.get("source_record_id"):
                extra, detail_endpoint = adapter.references(client, profile, record, cancel)
                merge_detail(record, extra, detail_endpoint)
            elif wos_allowed and record.get("source_record_id"):
                extra = wos.enrich(client, profile, record, cancel)
                merge_detail(record, extra, wos.URL + "/api/wos/references")
        except ProviderError as error:
            detail_error(progress, record, error)
            if error.status in {401, 403, 429} or error.state == "Quota excedida":
                progress["enrichment_unavailable"] = True
            if error.state in {"Quota excedida", "Serviço indisponível", "Parcial", "Cancelada"}:
                record["details_pending"] = True
                progress["transient_detail_block"] = True
        except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError):
            detail_error(progress, record, ProviderError("Resposta incompleta", "Formato inesperado no detalhe."))
    elif detail_allowed and progress.get("enrichment_unavailable"):
        record["metadata_status"] = "endpoint_unavailable"


def resume_details(client, item, provider, profile, progress, cancel, pages, output):
    progress.pop("transient_detail_block", None)
    progress.pop("enrichment_unavailable", None)
    for index, page in enumerate(pages):
        changed = False
        for row in page["records"]:
            if not row.get("details_pending") or cancel.is_set() or progress.get("transient_detail_block"):
                continue
            acquire_details(client, item, provider, profile, progress, cancel, row)
            if row.get("abstract_origin") == "missing" and has_value(row.get("abstract")):
                row["abstract_origin"] = "same_provider_detail"
            record_missing(row)
            changed = True
        if changed:
            checkpoints.revise(DATA, item, provider, index, page)
    for origin in ("initial", "same_provider_detail", "missing"):
        progress["acquisition"]["abstract_" + origin] = sum(row.get("abstract_origin") == origin for row in output)
    progress["acquisition"]["with_keywords"] = sum(
        bool(has_value(row.get("author_keywords")) or has_value(row.get("indexed_keywords"))) for row in output)


def merge_detail(record, extra, endpoint):
    provenance = record.setdefault("metadata_provenance", {})
    for field, value in extra.items():
        if has_value(value) and not has_value(record.get(field)):
            record[field] = value
            provenance[field] = endpoint
            if field == "abstract":
                record["abstract_retrieval_endpoint"] = endpoint


def detail_error(progress, record, error, view=None):
    progress["acquisition"]["failed_metadata_requests"] += 1
    error_count = progress.setdefault("metadata_errors", {})
    key = f"{view or 'detail'} | {error.status or 'sem HTTP'} | {error.state} | {error}"
    error_count[key] = error_count.get(key, 0) + 1
    record["metadata_status"] = error.state
    message = f"Metadados adicionais: {error}"
    if message not in progress["limitations"]:
        progress["limitations"].append(message)


def obtain_scopus_detail(client, profile, record, progress, preserve_raw):
    full = profile.scopus_full and not progress.get("scopus_full_unavailable")
    views = ([] if full and progress.get("scopus_meta_abs_unavailable") else ["META_ABS"]) + (["FULL"] if full else [])
    for view in views:
        try:
            extra, endpoint, _, payload = scopus.detail(client, profile, record, view)
        except ProviderError as error:
            if view == "META_ABS" and full and error.status in {400, 401, 403}:
                detail_error(progress, record, error, view)
                progress["scopus_meta_abs_unavailable"] = True
                continue
            if view == "FULL" and error.status in {400, 401, 403}:
                detail_error(progress, record, error, view)
                progress["scopus_full_unavailable"] = True
                return
            raise
        if endpoint is None:
            record["metadata_status"] = "missing_identifier"
            return
        merge_detail(record, extra, endpoint + "?view=" + view)
        if preserve_raw:
            record.setdefault("original_api_details", {})[view] = payload


def collect_provider(item, provider, profile, cancel, deadline=None):
    from .exports import FIELDS
    output = []
    progress = item["progress"][provider]
    restored = []
    if item.get("version") == "1.3.0":
        restored = checkpoints.pages(DATA, item, provider)
        if restored:
            for page in restored:
                output.extend(page["records"])
            existing = restored[-1]["progress"]
            for field in ("found", "target", "requested", "quota", "acquisition", "next_cursor"):
                if field in existing:
                    progress[field] = existing[field]
            if progress.get("requests", 0) < existing.get("requests", 0):
                for field in ("endpoints", "requests", "last_http", "metadata_errors"):
                    if field in existing:
                        progress[field] = existing[field]
            progress.update(saved=len(output), recovered=len(output))
    progress["startedAt"] = now()
    progress.setdefault("endpoints", {})
    progress.setdefault("acquisition", dict.fromkeys(
        ("abstract_initial", "abstract_same_provider_detail", "abstract_missing", "with_doi", "without_doi",
         "failed_metadata_requests", "normalization_failures", "with_keywords"), 0))
    missing = profile is None and PROVIDERS[provider].authentication not in {"none", "optional key"}
    if provider == "wos" and profile:
        progress["profile_mode"] = profile.mode
    if provider == "wos" and profile and profile.mode == "starter":
        progress["limitations"].append("Starter fornece metadados básicos conforme o plano.")
    if provider in {"scopus", "wos"} and profile and not profile.allow_enrichment:
        progress["limitations"].append("Recuperação adicional no provedor desativada no perfil.")
    try:
        if cancel.is_set():
            progress["state"] = "Cancelada"
        elif item.get("version") != "1.3.0" and not connections.selectable(provider):
            progress["state"] = "Não configurado"
            progress["limitations"].append("Valide a recuperação de metadados antes de selecionar esta base.")
        elif missing:
            progress["state"] = "Não configurado"
            progress["limitations"].append("Configure as credenciais deste provedor.")
        else:
            with httpx.Client(timeout=20, trust_env=False) as client:
                paced = PacedClient(client, PROVIDERS[provider], cancel, GATES[provider], audit=progress["endpoints"],
                                    deadline=deadline, backoff_path=backoff_path(provider))
                paced.progress = progress
                progress["consulted"] = True
                if restored and any(row.get("details_pending") for row in output):
                    resume_details(paced, item, provider, profile, progress, cancel, restored, output)
                progress["state"] = collect(paced, item, provider, profile, progress, cancel, output)
                if progress["state"] == "Concluída" and any(row.get("details_pending") for row in output):
                    progress["state"] = "Parcial"
    except ProviderError as error:
        progress["state"] = error.state
        progress["limitations"].append(str(error))
        progress["technical_error"] = {"http_status": error.status, "state": error.state, "quota": error.quota}
        if error.quota:
            progress.setdefault("quota", {}).update(error.quota)
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError):
        progress["state"] = "Resposta incompleta"
        progress["limitations"].append("Formato de resposta inesperado.")
    if progress["state"] == "Concluída":
        progress["cannot_resume"] = False
        progress.pop("technical_error", None)
    progress["finishedAt"] = now()
    blocked_until = backoff_at(provider)
    progress["next_eligible_at"] = datetime.fromtimestamp(blocked_until, timezone.utc).isoformat() if blocked_until > time() else None
    progress["requires_intervention"] = progress["state"] in {"Credencial inválida", "Permissão insuficiente", "Não configurado", "Consulta recusada"}
    progress["unavailable"] = [field for field in FIELDS if not any(
        record.get(field) not in (None, [], "") for record in output)]
    connections.observe_acquisition(provider, profile, progress, output)
    save(item)
    return output


def worker(item, credentials, cancel, deadline=None):
    research_id = item["id"]
    collected = {}
    try:
        futures = {p: POOL.submit(collect_provider, item, p, profile, cancel, deadline) for p, profile in credentials.items()}
        for provider, future in futures.items():
            try:
                collected[provider] = future.result()
            except Exception:
                item["progress"][provider]["state"] = "Resposta incompleta"
                item["progress"][provider]["limitations"].append("Erro interno durante a coleta.")
        if item.get("version") == "1.3.0":
            for provider in item["sources"]:
                if provider not in collected:
                    collected[provider] = [row for page in checkpoints.pages(DATA, item, provider) for row in page["records"]]
        states = [p["state"] for p in item["progress"].values()]
        item["status"] = ("cancelada" if cancel.is_set() else "concluída" if all(s == "Concluída" for s in states)
                          else "parcial" if any(collected.values()) or "Concluída" in states else "falhou")
        from .exports import persist_run, save_run_to_destination
        item["finishedAt"] = now()
        if item.get("version") == "1.3.0":
            item.setdefault("round_history", []).append({"round": item["round"], "finishedAt": item["finishedAt"],
                                                        "state": item["status"], "sources": list(credentials)})
            for provider, rows in collected.items():
                if rows or item["progress"][provider]["state"] == "Concluída":
                    try:
                        checkpoints.project_provider(DATA, item, provider, rows)
                    except (OSError, RuntimeError, ValueError):
                        item["storage_error"] = "A pasta autorizada está indisponível. Os downloads locais foram preservados."
            report_workbooks(item)
        persist_run(item, collected)
        if item.get("destination") and item.get("version") != "1.3.0":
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
            warnings = {p: conversion_for(item, p)[1] for p in item["sources"]}
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
        publications = {p: publication_plan(p, item) for p in item["sources"]}
        item["progress"] = {p: {"state": "Aguardando execução", "found": None, "requested": None,
                               "recovered": 0, "exported": 0, "query": queries[p],
                               "collection": COLLECTION[p], "adapter_version": "4",
                               "publication_filters": publications[p].describe(), "query_mode": query_mode(p, queries[p], warnings[p]),
                               "limitations": [note for note in (warnings[p], publications[p].limitation) if note]} for p in item["sources"]}
        item.update(status="executando", startedAt=now(), execution_id=item["id"], round=1)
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
            "artifacts", "artifact_round", "round_history", "round", "destination", "storage_error", "startedAt", "finishedAt", "execution_id"}}
        if original.get("destination"):
            item["destination"] = original["destination"]
        item.update(id=str(uuid4()), createdAt=now(), status="preparada", sources=providers,
                    equation_id=original.get("equation_id", original["id"]),
                    retry_of=original["id"], exports=[], progress={})
        save(item)
        return run(UUID(item["id"]))


@router.post("/{research_id}/round", status_code=202)
def next_round(research_id: UUID):
    with lock:
        item = load(research_id)
        if str(research_id) in jobs or item.get("version") != "1.3.0" or not item["progress"]:
            raise HTTPException(409, "Esta aquisição ainda não pode iniciar outra rodada.")
        credentials = {}
        blocked = {}
        for provider, progress in item["progress"].items():
            if progress["state"] == "Concluída":
                continue
            eligible_at = backoff_at(provider)
            if eligible_at > time():
                blocked[provider] = datetime.fromtimestamp(eligible_at, timezone.utc).isoformat()
                continue
            if progress.get("requires_intervention") and not connections.states.get(provider, {}).get("metadata_validated"):
                blocked[provider] = "Revalide a conexão."
                continue
            if progress.get("cannot_resume"):
                blocked[provider] = "Sem cursor utilizável."
                continue
            credentials[provider] = connections.profile_for(provider)
        if not credentials:
            message = "Nenhuma fonte elegível nesta rodada."
            if blocked:
                message += " " + " · ".join(f"{p}: {reason}" for p, reason in blocked.items())
            raise HTTPException(409, message)
        for provider in credentials:
            item["progress"][provider]["state"] = "Aguardando execução"
        item.update(status="executando", round=item.get("round", 1) + 1)
        item.pop("finishedAt", None)
        save(item)
        cancel = jobs[item["id"]] = Event()
        Thread(target=worker, args=(item, credentials, cancel, monotonic() + 30), daemon=True).start()
        return {"id": item["id"], "round": item["round"], "blocked": blocked}
