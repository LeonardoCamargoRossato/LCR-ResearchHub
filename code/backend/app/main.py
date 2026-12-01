from pathlib import Path
from datetime import datetime, timezone
from typing import Any
import os, uuid, webbrowser, json, zipfile
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .providers.scopus import ScopusProvider
from .providers.web_of_science import WebOfScienceProvider
from .storage.db import save_research, list_research, get_research
from .exports.excel import export_results

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "dist"
VERSION = "1.2.0"
app = FastAPI(title="LCR Research Hub Local API", version=VERSION)
connections: dict[str, dict[str, Any]] = {}
results: dict[str, dict[str, Any]] = {}

class ConnectionConfig(BaseModel):
    institution: str = "UFRGS"
    api_key: str = Field(min_length=1)
    insttoken: str | None = None
    api_mode: str = "starter"
    remember: bool = False

class ResearchInput(BaseModel):
    name: str
    question: str = ""
    methodology: str = "cienciometrica"
    keywords: list[str] = []
    generic_expression: str
    scopus_query: str = ""
    web_of_science_query: str = ""
    sources: list[str] = ["scopus", "wos"]
    limit: int = Field(default=10, ge=1, le=1000)
    execution_mode: str = "test"

class ExportInput(BaseModel):
    folder: str
    create_subfolder: bool = True

@app.get("/api/health")
def health():
    return {"status": "ok", "runtime": "local", "version": VERSION, "backend": "connected"}

@app.get("/api/providers")
def providers():
    return {"providers": [{"id":"scopus","name":"Scopus","available":True},{"id":"wos","name":"Web of Science","available":True}]}

@app.get("/api/connections")
def connection_states():
    return {key: {"status": value.get("status", "configured"), "institution": value.get("institution"), "api_mode": value.get("api_mode")} for key, value in connections.items()}

@app.post("/api/connections/{provider}/configure")
def configure_connection(provider: str, config: ConnectionConfig):
    if provider not in {"scopus", "wos"}: raise HTTPException(404, "Provedor não implementado.")
    connections[provider] = config.model_dump()
    connections[provider]["status"] = "configured"
    return {"provider": provider, "status": "configured", "institution": config.institution}

@app.post("/api/connections/{provider}/validate")
def validate_connection(provider: str):
    config = connections.get(provider)
    if not config: raise HTTPException(400, "Configure a credencial antes de validar.")
    try:
        client = ScopusProvider(config["api_key"], config.get("insttoken")) if provider == "scopus" else WebOfScienceProvider(config["api_key"], config.get("api_mode", "starter"))
        result = client.validate_connection()
        connections[provider]["status"] = result.get("status", "connected")
        return {"provider": provider, **result}
    except Exception as exc:
        connections[provider]["status"] = "error"
        raise HTTPException(502, str(exc))

@app.delete("/api/connections/{provider}")
def delete_connection(provider: str):
    connections.pop(provider, None)
    return {"provider": provider, "status": "not_configured"}

@app.post("/api/research")
def create_research(payload: ResearchInput):
    research_id = str(uuid.uuid4())
    item = payload.model_dump() | {"id": research_id, "created_at": datetime.now(timezone.utc).isoformat(), "status": "prepared", "results": {}}
    save_research(item)
    results[research_id] = item
    return item

@app.get("/api/research")
def research_history():
    return list_research()

@app.get("/api/research/{research_id}")
def research_detail(research_id: str):
    item = results.get(research_id) or get_research(research_id)
    if not item: raise HTTPException(404, "Pesquisa não encontrada.")
    return item

@app.post("/api/research/{research_id}/run")
def run_research(research_id: str):
    item = results.get(research_id) or get_research(research_id)
    if not item: raise HTTPException(404, "Pesquisa não encontrada.")
    run_results = {}
    for provider in item["sources"]:
        config = connections.get(provider)
        if not config:
            run_results[provider] = {"status":"not_configured","error":"Configure e valide este provedor."}
            continue
        try:
            client = ScopusProvider(config["api_key"], config.get("insttoken")) if provider == "scopus" else WebOfScienceProvider(config["api_key"], config.get("api_mode", "starter"))
            query = item["scopus_query"] if provider == "scopus" else item["web_of_science_query"]
            executed_query = query or item["generic_expression"]
            found = client.search(executed_query, item["limit"])
            records = found.records
            acquisition = {"records_requested": item["limit"], "records_retrieved": len(records), "records_with_doi": sum(bool(r.get("doi")) for r in records), "records_without_doi": sum(not bool(r.get("doi")) for r in records), "abstracts_initial": sum(bool(r.get("abstract")) for r in records), "additional_abstracts": 0, "records_without_abstract": sum(not bool(r.get("abstract")) for r in records), "failed_metadata_requests": 0, "endpoint_used": "Scopus Search API"}
            if provider == "scopus":
                records, extra = client.enrich_records(records)
                acquisition.update(extra)
                acquisition["records_without_abstract"] = sum(not bool(r.get("abstract")) for r in records)
                acquisition["endpoint_used"] = "Scopus Search API + Abstract Retrieval API META_ABS"
            run_results[provider] = {"status":"completed","total_found":found.total_found,"records_recovered":len(records),"limitations":found.limitations,"executed_query":executed_query,"acquisition":acquisition,"records":records}
        except Exception as exc:
            run_results[provider] = {"status":"error","error":str(exc),"records":[]}
    item["results"] = run_results; item["status"] = "completed"
    results[research_id] = item; save_research(item)
    return item

@app.post("/api/research/{research_id}/export")
def export_research(research_id: str, payload: ExportInput):
    item = results.get(research_id) or get_research(research_id)
    if not item: raise HTTPException(404, "Pesquisa não encontrada.")
    folder = Path(payload.folder).expanduser().resolve()
    if not folder.exists() or not folder.is_dir(): raise HTTPException(400, "Pasta de destino inválida.")
    target = folder / item["name"] if payload.create_subfolder else folder
    target.mkdir(parents=True, exist_ok=True)
    exported = {}
    for provider, data in item.get("results", {}).items():
        if data.get("status") != "completed": continue
        xlsx, csv_path = export_results(target, provider, data.get("records", []), {"research_id": research_id, "question": item["question"], "generic_expression": item["generic_expression"], "executed_query": data.get("executed_query", ""), "total_found": data.get("total_found", 0), "acquisition": data.get("acquisition", {})})
        exported[provider] = {"xlsx": str(xlsx), "csv": str(csv_path), "records": len(data.get("records", [])), "acquisition": data.get("acquisition", {})}
    manifest = {"research_id": research_id, "name": item["name"], "created_at": item.get("created_at"), "exported_at": datetime.now(timezone.utc).isoformat(), "search_equations": {provider: data.get("executed_query", "") for provider, data in item.get("results", {}).items()}, "exports": exported, "policy": "raw acquisition only; no deduplication, enrichment, classification or exclusion"}
    manifest_path = target / "manifest.json"
    report_path = target / "acquisition-report.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    report_path.write_text(json.dumps({"research_id": research_id, "providers": {provider: data.get("acquisition", {}) for provider, data in item.get("results", {}).items()}}, ensure_ascii=False, indent=2), encoding="utf-8")
    zip_path = target / f"LCR-ResearchHub-{research_id}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in target.iterdir():
            if path.is_file() and path != zip_path: archive.write(path, arcname=path.name)
    exported["_package"] = {"zip": str(zip_path), "manifest": str(manifest_path), "acquisition_report": str(report_path)}
    item["exports"] = exported; save_research(item)
    return {"research_id": research_id, "folder": str(target), "exports": exported}

@app.get("/api/research/{research_id}/download-zip")
def download_zip(research_id: str):
    item = results.get(research_id) or get_research(research_id)
    zip_path = (item or {}).get("exports", {}).get("_package", {}).get("zip")
    if not zip_path or not Path(zip_path).exists(): raise HTTPException(404, "Pacote ainda não exportado.")
    return FileResponse(zip_path, filename=Path(zip_path).name, media_type="application/zip")

@app.post("/api/storage/select-folder")
def select_folder():
    import shutil, subprocess
    if shutil.which("zenity"):
        result = subprocess.run(["zenity", "--file-selection", "--directory", "--title=LCR Research Hub: escolher pasta"], capture_output=True, text=True)
        if result.returncode == 0 and result.stdout.strip(): return {"path": str(Path(result.stdout.strip()).expanduser().resolve())}
        return {"cancelled": True}
    raise HTTPException(501, "Instale o Zenity para usar o seletor nativo.")

if DIST.exists():
    app.mount("/LCR-ResearchHub", StaticFiles(directory=DIST, html=True), name="legacy-frontend")
    app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
