from pathlib import Path
import json, sqlite3
ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "researchhub.sqlite3"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

def connection():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE IF NOT EXISTS research (id TEXT PRIMARY KEY, payload TEXT NOT NULL, created_at TEXT NOT NULL)")
    db.commit()
    return db

def save_research(payload: dict):
    with connection() as db:
        db.execute("INSERT OR REPLACE INTO research VALUES (?, ?, ?)", (payload["id"], json.dumps(payload, ensure_ascii=False), payload["created_at"]))
        db.commit()

def list_research():
    with connection() as db:
        return [json.loads(row["payload"]) for row in db.execute("SELECT payload FROM research ORDER BY created_at DESC")]

def get_research(research_id: str):
    with connection() as db:
        row = db.execute("SELECT payload FROM research WHERE id=?", (research_id,)).fetchone()
        return json.loads(row["payload"]) if row else None
