"""Collect OpenAlex works with a free-budget API key."""
from decimal import Decimal, InvalidOperation

from .common import ProviderError, fetch

URL = "https://api.openalex.org/works"
BUDGET_URL = "https://api.openalex.org/rate-limit"
JOURNALS = "type:article|review,primary_location.source.type:journal"
FREE_BUDGET = Decimal("1")


def budget(client, key):
    data, quota = fetch(client, BUDGET_URL, {"api_key": key}, {})
    try:
        limits = data["rate_limit"]
        daily = Decimal(str(limits["daily_budget_usd"]))
        remaining = Decimal(str(limits["daily_remaining_usd"]))
        prepaid = Decimal(str(limits["prepaid_balance_usd"]))
        cost = Decimal(str(limits["endpoint_costs_usd"]["search"]))
        if not all(value.is_finite() and value >= 0 for value in (daily, remaining, prepaid, cost)):
            raise ValueError()
    except (KeyError, TypeError, ValueError, InvalidOperation):
        raise ProviderError("Resposta incompleta", "Orçamento OpenAlex não pôde ser verificado.") from None
    if prepaid or daily > FREE_BUDGET:
        raise ProviderError("Permissão insuficiente", "O Research Hub aceita somente orçamento gratuito do OpenAlex.")
    if remaining < cost or remaining <= 0:
        raise ProviderError("Quota excedida", "Orçamento diário gratuito do OpenAlex esgotado.", quota=quota)
    return {**quota, "daily_budget_usd": str(daily), "daily_remaining_usd_before_page": str(remaining),
            "search_cost_usd": str(cost)}


def page(client, profile, query, offset, size, *, filters=None):
    key = profile.api_key.get_secret_value()
    account = budget(client, key)
    data, quota = fetch(client, URL, {"api_key": key, "search": query, "cursor": offset, "per_page": size,
                                     **(filters or {})}, {})
    meta = data["meta"]
    return int(meta["count"]), data["results"], meta.get("next_cursor"), {
        **account, **quota, **({"openalex_timed_out": "true"} if meta.get("timed_out") else {})}


def abstract_text(index):
    if not isinstance(index, dict) or not index:
        return None
    ordered = sorted((position, token) for token, positions in index.items() if isinstance(positions, list)
                     for position in positions if type(position) is int and position >= 0)
    return " ".join(token for _, token in ordered) or None


def normalize(raw):
    location = raw.get("primary_location") or {}
    source = location.get("source") or {}
    authorships = raw.get("authorships") or []
    return {
        "source_record_id": raw.get("id"), "doi": raw.get("doi"), "title": raw.get("title"),
        "authors": [entry["author"] for entry in authorships if entry.get("author")],
        "affiliations": [entry.get("institutions") or entry.get("raw_affiliation_strings") for entry in authorships],
        "publication_date": raw.get("publication_date"), "publication_year": raw.get("publication_year"),
        "source_title": source.get("display_name"), "issn": source.get("issn"),
        "abstract": abstract_text(raw.get("abstract_inverted_index")), "document_type": raw.get("type"),
        "citation_count": raw.get("cited_by_count"), "references": raw.get("referenced_works"),
        "language": raw.get("language"), "source_url": location.get("landing_page_url") or raw.get("id"),
        "open_access": (raw.get("open_access") or {}).get("is_oa"),
        "author_keywords": None, "indexed_keywords": raw.get("keywords"),
    }
