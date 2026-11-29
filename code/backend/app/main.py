from pathlib import Path
import subprocess
import shutil
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "dist"
app = FastAPI(title="LCR Research Hub Local API", version="1.1.1")

@app.get("/api/health")
def health():
    return {"status": "ok", "runtime": "local", "version": app.version}

@app.post("/api/storage/select-folder")
def select_folder():
    if shutil.which("zenity"):
        result = subprocess.run(["zenity", "--file-selection", "--directory", "--title=LCR Research Hub: escolher pasta"], capture_output=True, text=True)
        if result.returncode == 0 and result.stdout.strip():
            return {"path": str(Path(result.stdout.strip()).expanduser().resolve())}
        return {"cancelled": True}
    raise HTTPException(status_code=501, detail="Seletor nativo indisponível. Instale o pacote zenity.")

if DIST.exists():
    # Keep both routes during the transition so an older local dist cannot break.
    app.mount("/LCR-ResearchHub", StaticFiles(directory=DIST, html=True), name="legacy-frontend")
    app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
else:
    @app.get("/")
    def missing_build():
        return {"message": "Execute bash code/scripts/setup.sh."}
