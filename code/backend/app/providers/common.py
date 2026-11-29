import httpx

DIAGNOSTIC = {
    "scopus": 'TITLE-ABS-KEY("naturalistic decision making")',
    "wos": 'TS=("naturalistic decision making")',
}
COLLECTION = {"scopus": "Scopus", "wos": "Web of Science Core Collection (WOS)"}


class ProviderError(Exception):
    def __init__(self, state, message):
        super().__init__(message)
        self.state = state


def fetch(client, url, params, headers):
    try:
        response = client.get(url, params=params, headers=headers)
    except httpx.RequestError:
        raise ProviderError("Serviço indisponível", "Falha de rede ou tempo limite.") from None
    errors = {
        401: ("Credencial inválida", "Credencial recusada pelo provedor."),
        403: ("Permissão insuficiente", "Verifique a licença, a rede institucional e o token aplicável."),
        429: ("Quota excedida", "Aguarde a renovação da quota indicada pelo provedor."),
        400: ("Consulta recusada", "Revise a equação ou os limites da API."),
    }
    if response.status_code != 200:
        raise ProviderError(*errors.get(response.status_code, ("Serviço indisponível", "Resposta HTTP inesperada.")))
    try:
        data = response.json()
        if not isinstance(data, dict):
            raise ValueError()
    except ValueError:
        raise ProviderError("Serviço indisponível", "Resposta inválida do provedor.") from None
    return data, {k: v for k, v in response.headers.items() if k.startswith(("x-ratelimit-", "x-rate-limit-", "x-rec-", "x-req-"))}


def list_of(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def values(items, key):
    return [item[key] for item in list_of(items) if isinstance(item, dict) and item.get(key) is not None] or None
