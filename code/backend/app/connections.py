import json
from collections.abc import Callable
from typing import Literal
from time import monotonic
from datetime import datetime, timezone
import os

from . import credential_files
from .providers.registry import BASE_COMPLEMENTARY, PROVIDERS
from .providers.inventory import GROUPS, INVENTORY, ORDER

import keyring
from fastapi import APIRouter, HTTPException
from pydantic import AliasChoices, BaseModel, Field, SecretStr

Provider = Literal["scopus", "wos", "ieee_xplore", "semantic_scholar", "springer_nature", "arxiv", "crossref", "europe_pmc", "pubmed", "openalex", "nasa_ads", "springer_oa", "doaj", "plos", "aps_harvest", "jstage"]
router = APIRouter(prefix="/api")
SERVICE = "LCR Research Hub"
profiles = {}
states = {}
remembered = {}
store_kind = {}
validated = {}
validator: Callable


class Profile(BaseModel):
    institution: Literal["UFRGS", "ITA", "outro"] = "UFRGS"
    api_key: SecretStr = Field(min_length=1, max_length=4096)
    token: SecretStr | None = Field(default=None, max_length=4096, validation_alias=AliasChoices("token", "insttoken"))
    mode: Literal["starter", "expanded"] = Field(default="starter", validation_alias=AliasChoices("mode", "api_mode"))
    remember: bool = False
    allow_enrichment: bool = False
    scopus_full: bool = False


def secure_store():
    backend = keyring.get_keyring()
    if type(backend).__module__ == "keyring.backends.chainer":
        candidates = backend.backends
    else:
        candidates = [backend]
    return next((candidate for candidate in candidates if type(candidate).__module__ in {
        "keyring.backends.SecretService", "keyring.backends.kwallet",
    }), None)


def profile_for(provider):
    definition = PROVIDERS.get(provider)
    if definition and definition.authentication == "none":
        return None
    if provider not in profiles:
        try:
            store = secure_store()
            raw = store.get_password(SERVICE, provider) if store else None
        except Exception:
            raw = None
        kind = "keyring"
        try:
            if not raw:
                raw = credential_files.load(provider)
                kind = "file"
            if raw:
                profiles[provider] = Profile.model_validate_json(raw)
                remembered[provider] = True
                store_kind[provider] = kind
        except Exception:
            pass
    return profiles.get(provider)


def selectable(provider):
    return provider in {"scopus", "wos", "ieee_xplore", "springer_nature"} | BASE_COMPLEMENTARY or bool(states.get(provider, {}).get("metadata_validated"))


def public(provider):
    profile = profile_for(provider)
    authentication = PROVIDERS[provider].authentication if provider in PROVIDERS else "key"
    return {
        "credentials_configured": profile is not None,
        "selectable": selectable(provider),
        "configured": profile is not None or authentication in {"none", "optional key"},
        "institution": profile.institution if profile else "UFRGS",
        "mode": profile.mode if profile else "starter",
        "allow_enrichment": profile.allow_enrichment if profile else False,
        "scopus_full": profile.scopus_full if profile else False,
        "remembered": remembered.get(provider, False),
        "credential_storage": store_kind.get(provider),
        **states.get(provider, {"state": "Aguardando validação" if profile or authentication in {"none", "optional key"} else "Não configurado"}),
    }


def observe_acquisition(provider, profile, progress, records):
    if profiles.get(provider) is not profile:
        return
    result = states.get(provider, {})
    if progress["state"] in {"Credencial inválida", "Permissão insuficiente", "Quota excedida"}:
        states[provider] = {"state": progress["state"], "quota": progress.get("quota", {}),
                            "message": next(iter(reversed(progress["limitations"])), None)}
        validated.pop(provider, None)
    elif any(row.get("title") or row.get("doi") or row.get("abstract") for row in records):
        states[provider] = {**result, "state": result.get("state") if result.get("metadata_validated") else "Conectado",
                            "metadata_validated": True, "authentication_verified": profile is not None,
                            "quota": progress.get("quota", {})}


@router.get("/providers")
def providers():
    published = []
    ordered = [key for group in GROUPS.values() for key in group] + [key for key in INVENTORY if key not in ORDER]
    for key in ordered:
        inventory = INVENTORY[key]
        source = {**inventory, "group": ORDER.get(key, "technical")}
        if key not in PROVIDERS:
            published.append({**source, "implementation": "planned", "selectable": False})
            continue
        value = PROVIDERS[key]
        connection = public(key)
        published.append({**value.catalog(key), **source, "selectable": connection["selectable"],
                          "credentials_configured": connection["credentials_configured"],
                          "connection_state": connection["state"], "authentication_verified": connection.get("authentication_verified", False),
                          "live_validated": connection.get("metadata_validated", False), "quota": connection.get("quota", {}),
                          "reasons": connection.get("reasons", []), "message": connection.get("message")})
    return {"scopus": ["standard"], "wos": ["starter", "expanded"], "providers": published}


@router.get("/connections")
def connections():
    return {name: public(name) for name in PROVIDERS}


@router.post("/connections/{provider}/configure")
def configure(provider: Provider, profile: Profile):
    if provider in PROVIDERS and PROVIDERS[provider].authentication == "none":
        raise HTTPException(409, "Este provedor dispensa credenciais.")
    previous = profile_for(provider)
    if previous and remembered.get(provider) and not profile.remember:
        remove(provider)
    profiles[provider] = profile
    states.pop(provider, None)
    validated.pop(provider, None)
    remembered[provider] = False
    if profile.remember:
        payload = profile.model_dump(exclude={"api_key", "token"})
        payload["api_key"] = profile.api_key.get_secret_value()
        payload["token"] = profile.token.get_secret_value() if profile.token else None
        serialized = json.dumps(payload)
        try:
            store = secure_store()
            if store:
                try:
                    store.set_password(SERVICE, provider, serialized)
                except Exception:
                    if store_kind.get(provider) == "keyring":
                        raise
                    store = None
            if store:
                if store_kind.get(provider) == "file":
                    credential_files.change(provider, None)
                store_kind[provider] = "keyring"
            else:
                credential_files.change(provider, serialized)
                store_kind[provider] = "file"
            remembered[provider] = True
        except Exception:
            remembered[provider] = bool(store_kind.get(provider))
            return {**public(provider), "memory_only": True}
    return {**public(provider), "memory_only": profile.remember and not remembered[provider]}


@router.post("/connections/{provider}/validate")
def validate(provider: Provider, refresh: bool = False):
    profile = profile_for(provider)
    if profile is None and PROVIDERS[provider].authentication not in {"none", "optional key"}:
        raise HTTPException(409, "Configure as credenciais primeiro.")
    if not refresh and validated.get(provider, 0) > monotonic():
        return public(provider)
    states[provider] = {"state": "Validando conexão"}
    result = validator(provider, profile)
    result["tested_at"] = datetime.now(timezone.utc).isoformat()
    if profiles.get(provider) is profile:
        states[provider] = result
        if result["state"].startswith("Conectado"):
            validated[provider] = monotonic() + 900
        else:
            validated.pop(provider, None)
    return public(provider)


@router.delete("/connections/{provider}")
def remove(provider: Provider):
    profile_for(provider)
    if remembered.get(provider):
        try:
            if store_kind.get(provider) == "file":
                credential_files.change(provider, None)
            else:
                store = secure_store()
                if not store:
                    raise RuntimeError()
                store.delete_password(SERVICE, provider)
        except Exception:
            raise HTTPException(503, "Desbloqueie o chaveiro para remover a credencial salva.") from None
    profiles.pop(provider, None)
    remembered.pop(provider, None)
    store_kind.pop(provider, None)
    states.pop(provider, None)
    validated.pop(provider, None)
    return public(provider)


class Batch(BaseModel):
    providers: list[Provider] = Field(default_factory=lambda: list(PROVIDERS), min_length=1, max_length=len(PROVIDERS))
    profiles: dict[Provider, Profile] = Field(default_factory=dict)
    refresh: bool = False


@router.post("/connections/batch")
def batch(payload: Batch):
    result = {}
    for provider in dict.fromkeys(payload.providers):
        try:
            if provider in payload.profiles:
                configure(provider, payload.profiles[provider])
            result[provider] = validate(provider, payload.refresh)
        except HTTPException as error:
            result[provider] = {**public(provider), "message": error.detail}
    return result


class EnvironmentImport(BaseModel):
    remember: bool = False


@router.post("/credentials/import-environment")
def import_environment(options: EnvironmentImport):
    imported = []
    for provider, key in credential_files.imported():
        if provider not in INVENTORY or profile_for(provider) is not None:
            continue
        token = (os.environ.get("ELSEVIER_INST_TOKEN") or "").strip() or None if provider == "scopus" else None
        configure(provider, Profile(api_key=key, token=token, remember=options.remember))
        imported.append(provider)
    return {"imported": imported}
