import asyncio
import io
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from openpyxl import load_workbook

from backend.app import connections, credential_files, exports, research
from backend.app.main import app
from backend.app.providers.common import ProviderError, fetch
from backend.app.providers import scopus, wos

FIXTURE = {
    "eid": "2-s2.0-123", "dc:title": "=1+1", "prism:doi": "10.0000/synthetic",
    "prism:issn": "00123456", "citedby-count": "3",
}


class LocalTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.directory_path = Path(self.directory.name)
        self.enterContext(patch.object(research, "DATA", self.directory_path))
        self.enterContext(patch.object(credential_files, "CONFIG", self.directory_path / "credentials"))
        self.enterContext(patch.object(connections, "secure_store", return_value=None))
        self.headers = {"X-LCR-Session": self.request("GET", "/api/health").json()["session"]}
        for mapping in (connections.profiles, connections.states, connections.remembered, research.records):
            mapping.clear()

    def request(self, method, path, **options):
        async def send():
            transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 42000))
            async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8765") as client:
                # Keeps the event loop responsive in restricted runners where
                # cross-thread wakeups can be delayed.
                request = asyncio.create_task(client.request(method, path, **options))
                while not request.done():
                    await asyncio.sleep(0.005)
                return await request
        return asyncio.run(send())

    def api(self, method, path, data=None):
        return self.request(method, "/api" + path, json=data, headers=self.headers)

    def test_local_security_and_input_redaction(self):
        self.assertEqual(self.request("GET", "/api/connections").status_code, 403)
        for headers in ({"Host": "remote.invalid"}, {"Origin": "http://remote.invalid"},
                        {"Sec-Fetch-Site": "cross-site"}):
            self.assertEqual(self.request("GET", "/api/health", headers=headers).status_code, 403)
        bad = self.api("POST", "/connections/scopus/configure", {"api_key": "SECRET-FIXTURE", "mode": "invalid"})
        self.assertEqual(bad.status_code, 422)
        self.assertNotIn("SECRET-FIXTURE", bad.text)
        good = self.api("POST", "/connections/scopus/configure", {"api_key": "SECRET-FIXTURE", "remember": True})
        self.assertEqual(good.json()["credential_storage"], "file")
        self.assertNotIn("SECRET-FIXTURE", good.text)

    def test_imports_environment_and_enforces_private_permissions(self):
        import os
        import stat
        with patch.dict(os.environ, {"SCOPUS_API_KEY": "", "ELSEVIER_API_KEY": "SYNTHETIC_ENV_KEY"}):
            result = self.api("POST", "/credentials/import-environment", {"remember": True})
        self.assertEqual(result.status_code, 200)
        self.assertIn("scopus", result.json()["imported"])
        connections.profiles.clear()
        self.assertTrue(self.api("GET", "/connections").json()["scopus"]["credentials_configured"])
        folder = credential_files.CONFIG
        self.assertEqual(stat.S_IMODE(folder.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((folder / credential_files.FILE).stat().st_mode), 0o600)
        self.assertNotIn("SYNTHETIC_ENV_KEY", self.api("GET", "/connections").text)
        self.assertEqual(self.api("DELETE", "/connections/scopus").status_code, 200)

    def test_adapters_and_errors(self):
        profile = connections.Profile(api_key="synthetic")
        for status, expected in ((401, "Credencial inválida"), (403, "Permissão insuficiente"),
                                 (429, "Quota excedida"), (500, "Serviço indisponível")):
            with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(status))) as client:
                with self.assertRaises(ProviderError) as error:
                    fetch(client, "https://example.invalid/", {}, {})
                self.assertEqual(error.exception.state, expected)
        def response(request):
            query = request.url.params
            if request.url.host == "api.elsevier.com":
                self.assertEqual(query["query"], "confirmed scopus")
                return httpx.Response(200, json={"search-results": {
                    "opensearch:totalResults": "2", "entry": [FIXTURE], "cursor": {"@next": "abc"}}})
            self.assertEqual(query["db"], "WOS")
            self.assertEqual(query["page"], "2")
            return httpx.Response(200, json={"metadata": {"total": 2}, "hits": [{"uid": "WOS:SYNTHETIC",
                "citations": [{"db": "WOS", "count": 7}]}]})
        with httpx.Client(transport=httpx.MockTransport(response)) as client:
            self.assertEqual(scopus.page(client, profile, "confirmed scopus", "*", 1)[2], "abc")
            record = wos.normalize(wos.page(client, profile, "confirmed wos", 1, 1)[1][0])
            self.assertEqual(record["citation_count"], 7)
            self.assertIsNone(record["doi"])
            self.assertNotIn("abstract", record)

    def configure(self):
        for provider in ("scopus", "wos"):
            self.assertEqual(self.api("POST", f"/connections/{provider}/configure", {
                "api_key": "SECRET-FIXTURE",
            }).status_code, 200)

    def create(self):
        item = self.api("POST", "/research", {
            "name": "Pesquisa sintética", "question": "Qual é a pergunta?",
            "sources": ["wos", "scopus"], "mode": "custom", "limit": 4,
            "scopusQuery": "confirmed scopus", "webOfScienceQuery": "confirmed wos",
            "authorize_retention": True, "journal_articles_only": False,
        })
        self.assertEqual(item.status_code, 200)
        return "/research/" + item.json()["id"]

    def wait(self, path):
        for _ in range(100):
            item = self.api("GET", path + "/progress").json()
            if item["status"] != "executando":
                return item
            time.sleep(0.02)
        self.fail("Worker did not finish")

    def test_partial_run_export_and_history(self):
        self.configure()
        path = self.create()
        def scopus_page(client, profile, query, offset, size):
            if query != "confirmed scopus":
                return 1, [FIXTURE], None, {}
            if offset == "*":
                return 2, [FIXTURE], "next", {}
            self.assertEqual(offset, "next")
            return 2, [FIXTURE, {**FIXTURE, "eid": "2-s2.0-456"}], None, {}
        with patch.object(scopus, "page", side_effect=scopus_page), patch.object(wos, "page", side_effect=
                ProviderError("Quota excedida", "Synthetic quota")):
            self.assertIn("Conectado", self.api("POST", "/connections/scopus/validate").json()["state"])
            self.assertEqual(self.api("POST", path + "/run").status_code, 202)
            item = self.wait(path)
        self.assertEqual(item["status"], "parcial")
        self.assertEqual(item["progress"]["scopus"]["query"], "confirmed scopus")
        self.assertEqual(item["progress"]["scopus"]["recovered"], 2)
        self.assertEqual(item["progress"]["wos"]["state"], "Quota excedida")
        output = self.directory_path / "output"
        output.mkdir()
        options = {"folder_id": exports.authorize(output)["id"], "subfolder": False, "csv": True}
        self.assertEqual(self.api("POST", path + "/export", options).status_code, 200)
        self.assertEqual(self.api("POST", path + "/export", options).status_code, 409)
        book = load_workbook(output / "Scopus.xlsx")
        self.assertEqual(len(book.sheetnames), 4)
        self.assertEqual(book.active.max_row, 3)
        self.assertEqual(book.active["E2"].data_type, "s")
        self.assertEqual(book.active["E2"].value, "=1+1")
        self.assertEqual(book.active["Y2"].value, "00123456")
        self.assertIn("'=1+1", (output / "Scopus.csv").read_text(encoding="utf-8-sig"))
        self.assertNotIn("SECRET-FIXTURE", (output / "ResearchMetadata.json").read_text())
        self.assertEqual(self.api("GET", "/research").json()[0]["progress"]["scopus"]["exported"], 2)
        research.records.clear()
        self.assertEqual(self.api("GET", path + "/download/scopus/xlsx").status_code, 200)
        copy = self.directory_path / "copy"
        copy.mkdir()
        self.assertEqual(self.api("POST", path + "/export", {
            "folder_id": exports.authorize(copy)["id"], "subfolder": False,
        }).status_code, 200)
        self.assertEqual((output / "Scopus.xlsx").read_bytes(), (copy / "Scopus.xlsx").read_bytes())
        (output / "Scopus.xlsx").unlink()
        self.assertFalse(self.api("GET", path + "/exports").json()[0]["available"])

    def test_cancel_and_path_swap(self):
        self.configure()
        path = self.create()
        def delayed(*args):
            time.sleep(0.2)
            return 10, [FIXTURE], "next", {}
        with patch.object(scopus, "page", side_effect=delayed):
            self.assertEqual(self.api("POST", path + "/run").status_code, 202)
            self.assertEqual(self.api("POST", path + "/cancel").status_code, 200)
            self.assertEqual(self.wait(path)["status"], "cancelada")
        folder = self.directory_path / "folder"
        folder.mkdir()
        key = exports.authorize(folder)["id"]
        folder.rename(self.directory_path / "previous")
        folder.mkdir()
        with self.assertRaises(OSError), exports.destination(exports.Destination(folder_id=key), {}):
            self.fail("Replacement folder accepted")

    def test_expanded_fields_and_quota(self):
        record = {"UID": "WOS:SYNTHETIC", "dynamic_data": {
            "citation_related": {"tc_list": {"silo_tc": [
                {"coll_id": "WOK", "local_count": 20}, {"coll_id": "WOS", "local_count": 7},
            ]}},
        }}
        profile = connections.Profile(api_key="synthetic", mode="expanded")
        def response(request):
            self.assertEqual(request.url.path, "/api/wos")
            self.assertEqual(request.url.params["firstRecord"], "51")
            return httpx.Response(200, headers={"X-REC-AmtPerYear-Remaining": "100"},
                json={"QueryResult": {"RecordsFound": 51}, "Data": {"Records": {"records": {"REC": [record]}}}})
        with httpx.Client(transport=httpx.MockTransport(response)) as client:
            total, batch, _, quota = wos.page(client, profile, "TS=(fixture)", 50, 50)
        self.assertEqual(total, 51)
        self.assertEqual(wos.normalize(batch[0])["citation_count"], 7)
        self.assertEqual(quota["x-rec-amtperyear-remaining"], "100")

    def test_long_text_round_trip(self):
        item = research.Research(name="Fixture", question="Test", sources=["wos"]).model_dump()
        item.update(id="fixture", progress={"wos": {"query": "TS=(test)", "collection": "WOS"}})
        text = "📚" * 33000
        book = load_workbook(io.BytesIO(exports.workbook(item, "wos", [{"abstract": text}])))
        chunks = list(book["05 - Textos longos"].values)[1:]
        self.assertEqual("".join(row[-1] for row in chunks), text)


if __name__ == "__main__":
    unittest.main()
