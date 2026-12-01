import httpx

class ProviderError(Exception):
    def __init__(self, state, message, *, status=None, quota=None):
        super().__init__(message)
        self.state = state
        self.status = status
        self.quota = quota or {}


def fetch_response(client, url, params, headers):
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
    quota = quota_headers(response)
    if response.status_code != 200:
        state, message = errors.get(response.status_code, ("Serviço indisponível", "Resposta HTTP inesperada."))
        raise ProviderError(state, message, status=response.status_code, quota=quota)
    return response, quota


def quota_headers(response):
    return {k: v for k, v in response.headers.items()
            if k.startswith(("x-ratelimit-", "x-rate-limit-", "x-rec-", "x-req-", "retry-after"))
            and v.isascii() and v.isdecimal()}


def fetch(client, url, params, headers):
    response, quota = fetch_response(client, url, params, headers)
    try:
        data = response.json()
        if not isinstance(data, dict):
            raise ValueError()
    except ValueError:
        raise ProviderError("Resposta incompleta", "Resposta inválida do provedor.", status=response.status_code, quota=quota) from None
    return data, quota


def list_of(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def values(items, key):
    return [item[key] for item in list_of(items) if isinstance(item, dict) and item.get(key) is not None] or None
