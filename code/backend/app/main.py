import logging
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import connections, exports, projects, research
from .security import TOKEN, LoopbackProtection

# Some providers require secrets in HTTPS query parameters.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "dist"
app = FastAPI(title="LCR Research Hub Local API", version="1.2.0", docs_url=None, redoc_url=None, openapi_url="/api/openapi.json")
app.add_middleware(LoopbackProtection)


@app.exception_handler(RequestValidationError)
async def invalid_input(request: Request, error: RequestValidationError):
    return JSONResponse(status_code=422, content={"detail": "Revise os campos e limites informados.",
                                                 "fields": [item["loc"] for item in error.errors()]})


@app.get("/api/health")
async def health():
    return {"service": "lcr-research-hub", "status": "ok", "runtime": "local", "version": app.version,
            "build": os.getenv("LCR_BUILD_ID", "local"), "session": TOKEN, "instance": os.getenv("LCR_INSTANCE_ID", "")}


app.include_router(connections.router)
app.include_router(research.router)
app.include_router(projects.router)
app.include_router(exports.router)

if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
else:
    @app.get("/")
    def missing_build():
        return {"message": "Execute bash code/scripts/setup.sh."}
