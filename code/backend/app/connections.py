import json
from collections.abc import Callable
from typing import Literal

import keyring
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, SecretStr

Provider = Literal["scopus", "wos"]
router = APIRouter(prefix="/api")
SERVICE = "LCR Research Hub"
profiles = {}
states = {}
remembered = {}
validator: Callable


class Profile(BaseModel):
    institution: Literal["UFRGS", "ITA", "outro"] = "UFRGS"
    api_key: SecretStr = Field(min_length=1, max_length=4096)
    token: SecretStr | None = Field(default=None, max_length=4096)
    mode: Literal["starter", "expanded"] = "starter"
    remember: bool = False
    allow_enrichment: bool = False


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
    if provider not in profiles:
        try:
            store = secure_store()
            raw = store.get_password(SERVICE, provider) if store else None
            if raw:
                profiles[provider] = Profile.model_validate_json(raw)
                remembered[provider] = True
        except Exception:
            pass
    return profiles.get(provider)


def public(provider):
    profile = profile_for(provider)
    return {
        "configured": profile is not None,
        "institution": profile.institution if profile else "UFRGS",
        "mode": profile.mode if profile else "starter",
        "allow_enrichment": profile.allow_enrichment if profile else False,
        "remembered": remembered.get(provider, False),
        **states.get(provider, {"state": "Aguardando validação" if profile else "Não configurado"}),
    }


@router.get("/providers")
def providers():
    return {"scopus": ["standard"], "wos": ["starter", "expanded"]}


@router.get("/connections")
def connections():
    return {name: public(name) for name in ("scopus", "wos")}


@router.post("/connections/{provider}/configure")
def configure(provider: Provider, profile: Profile):
    previous = profile_for(provider)
    if previous and remembered.get(provider) and not profile.remember:
        remove(provider)
    profiles[provider] = profile
    states.pop(provider, None)
    remembered[provider] = False
    try:
        store = secure_store() if profile.remember else None
        if store:
            payload = profile.model_dump(exclude={"api_key", "token"})
            payload["api_key"] = profile.api_key.get_secret_value()
            payload["token"] = profile.token.get_secret_value() if profile.token else None
            store.set_password(SERVICE, provider, json.dumps(payload))
            remembered[provider] = True
    except Exception:
        pass
    return {**public(provider), "memory_only": profile.remember and not remembered[provider]}


@router.post("/connections/{provider}/validate")
def validate(provider: Provider):
    profile = profile_for(provider)
    if profile is None:
        raise HTTPException(409, "Configure as credenciais primeiro.")
    states[provider] = {"state": "Validando conexão"}
    result = validator(provider, profile)
    if profiles.get(provider) is profile:
        states[provider] = result
    return public(provider)


@router.delete("/connections/{provider}")
def remove(provider: Provider):
    profile_for(provider)
    if remembered.get(provider):
        try:
            store = secure_store()
            if not store:
                raise RuntimeError()
            store.delete_password(SERVICE, provider)
        except Exception:
            raise HTTPException(503, "Desbloqueie o chaveiro para remover a credencial salva.") from None
    profiles.pop(provider, None)
    remembered.pop(provider, None)
    states.pop(provider, None)
    return public(provider)
