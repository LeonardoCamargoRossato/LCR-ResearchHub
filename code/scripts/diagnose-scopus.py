"""Run an authorized, local Scopus Abstract Retrieval diagnostic on up to ten DOIs."""
import argparse
import csv
import getpass
import json
import logging
import sys
from pathlib import Path
from threading import Event

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx

from backend.app.connections import Profile, profile_for
from backend.app.providers.common import ProviderError
from backend.app.providers.registry import PROVIDERS
from backend.app.providers.scopus import detail
from backend.app.providers.transport import Gate, PacedClient


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--view", choices=("BASIC", "META", "META_ABS", "FULL"), default="META_ABS")
    parser.add_argument("--authorized", action="store_true", help="Confirm the selected view is authorized.")
    args = parser.parse_args()
    if not args.authorized:
        parser.error("Confirme a permissão para testar a visão selecionada.")
    with args.csv.open(encoding="utf-8-sig", newline="") as file:
        rows = [value for row in csv.DictReader(file) if (value := row.get("doi", "").strip())][:10]
    if not rows:
        parser.error("Nenhum DOI encontrado no CSV.")
    profile = profile_for("scopus")
    if profile is None:
        if not sys.stdin.isatty():
            parser.error("Chaveiro indisponível. Use um terminal interativo.")
        profile = Profile(api_key=getpass.getpass("Elsevier API Key: "),
                          token=getpass.getpass("InstToken (opcional): ") or None)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    results = []
    audit = {}
    with httpx.Client(timeout=20, trust_env=False) as client:
        paced = PacedClient(client, PROVIDERS["scopus"], Event(), Gate(), audit)
        for index, doi in enumerate(rows, start=1):
            try:
                fields, endpoint, quota, _ = detail(paced, profile, {"doi": doi}, args.view)
                results.append({"row": index, "http_status": 200 if endpoint else None,
                                "abstract_available": bool(fields.get("abstract")), "quota": quota})
            except ProviderError as error:
                results.append({"row": index, "http_status": error.status, "state": error.state,
                                "message": str(error), "quota": error.quota})
                if error.status in {401, 403, 429} or error.status is None:
                    break
    print(json.dumps({"view": args.view, "institutional_token_present": profile.token is not None,
                      "rows_selected": len(rows), "results": results, "requests": audit},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
