import hmac
import secrets

from fastapi.responses import JSONResponse
from starlette.datastructures import Headers, MutableHeaders

TOKEN = secrets.token_urlsafe(32)
HOSTS = {"127.0.0.1:8765", "localhost:8765"}


class LoopbackProtection:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        host = headers.get("host")
        origin = headers.get("origin")
        peer = scope.get("client")
        api = scope["path"].startswith("/api/")
        if (host not in HOSTS or not peer or peer[0] not in {"127.0.0.1", "::1"}
                or (origin is not None and origin != f"http://{host}")
                or headers.get("sec-fetch-site") not in {None, "none", "same-origin"}):
            await JSONResponse({"detail": "Acesso restrito ao aplicativo local."}, status_code=403)(scope, receive, send)
            return
        if api and scope["path"] != "/api/health":
            if not hmac.compare_digest(headers.get("x-lcr-session", "").encode(), TOKEN.encode()):
                await JSONResponse({"detail": "Sessão local expirada. Recarregue a página."}, status_code=403)(
                    scope, receive, send)
                return

        async def send_protected(message):
            if api and message["type"] == "http.response.start":
                outbound = MutableHeaders(scope=message)
                outbound["Cache-Control"] = "no-store"
                outbound["X-Content-Type-Options"] = "nosniff"
            await send(message)

        await self.app(scope, receive, send_protected)
