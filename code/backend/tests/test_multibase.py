import asyncio
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from threading import Event
from time import monotonic, sleep
from unittest.mock import patch
from zipfile import ZipFile

import httpx

from backend.app import connections, credential_files, exports, research
from backend.app.main import app
from backend.app.providers.query import Boolean, parse, translate
from backend.app.providers.transport import Gate, PacedClient, retry_delay


class Equations(unittest.TestCase):
    def test_precedence_and_fields(self):
        tree = parse('title:"machine learning" OR abstract:robotics AND NOT year:2001')
        self.assertIsInstance(tree, Boolean)
        self.assertEqual(tree.operator, "OR")
        self.assertEqual(tree.right.operator, "AND")
        self.assertEqual(translate(tree, "wos"), '(TI=("machine learning") OR (AB=(robotics) AND NOT PY=(2001)))')
        with self.assertRaises(ValueError):
            translate(tree, "arxiv")
        with self.assertRaises(ValueError):
            parse('"unfinished')

    def test_retry_after_and_cancel(self):
        sent = []
        gate = Gate()
        provider = research.PROVIDERS["arxiv"]
        cancel = Event()

        def mock_request(request):
            sent.append(request)
            return httpx.Response(429, headers={"Retry-After": "120"})

        with httpx.Client(transport=httpx.MockTransport(mock_request)) as client:
            paced = PacedClient(client, provider, cancel, gate)
            self.assertEqual(paced.get("https://example.test").status_code, 429)
            with self.assertRaisesRegex(Exception, "janela"):
                paced.get("https://example.test")
        self.assertEqual(len(sent), 1)
        self.assertEqual(retry_delay("invalid", 4), 4)


class Runtime(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.calls = []
        self.denied = True
        self.hold = False
        self.pause_crossref = False
        self.all_providers = False
        self.entered = Event()

        def mock_request(request):
            provider = request.url.host
            self.calls.append((provider, dict(request.url.params)))
            if provider == "api.elsevier.com":
                if self.denied:
                    return httpx.Response(403, json={"private": "UNEXPORTED_SECRET"})
                return httpx.Response(200, json={"search-results": {"opensearch:totalResults": "1",
                                                                    "entry": [{"eid": "sc-1", "dc:title": "A"}]}})
            if provider == "api.crossref.org":
                if self.hold:
                    self.entered.set()
                    sleep(0.12)
                    return httpx.Response(200, text="Unexpected response")
                cursor = request.url.params["cursor"]
                if self.pause_crossref and cursor != "*":
                    return httpx.Response(503, headers={"Retry-After": "90"})
                index = 1 if cursor == "*" else 2
                return httpx.Response(200, json={"message": {"total-results": 2,
                    "items": [{"DOI": f"10.000/{index}", "title": [" =1, café"], "author": [{"given": "João"}]}],
                    "next-cursor": "second"}})
            if self.all_providers:
                if provider == "api.jstage.jst.go.jp":
                    return httpx.Response(200, text='<feed xmlns="http://www.w3.org/2005/Atom" xmlns:o="http://a9.com/-/spec/opensearch/1.1/"><result><status>0</status></result><o:totalResults>1</o:totalResults><entry><id>fixture</id><article_title><en>Mock</en></article_title></entry></feed>')
                if provider == "api.adsabs.harvard.edu":
                    return httpx.Response(200, json={"response":{"numFound":1, "docs":[{"bibcode":"abc", "title":["Fixture"]}]}})
                if provider == "doaj.org":
                    return httpx.Response(200, json={"total":1,"results":[{"id":"doc","bibjson":{"title":"Fixture"}}]})
                if provider == "api.plos.org":
                    return httpx.Response(200, json={"response":{"numFound":1,"docs":[{"id":"doc","title_display":"Fixture"}]}})
                if provider == "api.openalex.org":
                    if request.url.path == "/rate-limit":
                        return httpx.Response(200, json={"rate_limit": {"daily_budget_usd": 1, "prepaid_balance_usd": 0,
                            "daily_remaining_usd": 0.5, "endpoint_costs_usd": {"search": 0.001}}})
                    self.assertIn("source.type:journal", request.url.params["filter"])
                    return httpx.Response(200, json={"meta": {"count": 1}, "results": [{"id": "fixture", "title": "Mock",
                        "abstract_inverted_index": {"metadata": [1], "Original": [0]}}]})
                samples = {
                    "api.clarivate.com": {"metadata": {"total": 1}, "hits": [{"uid": "WOS:f", "title": "Mock"}]},
                    "ieeexploreapi.ieee.org": {"total_records": 1, "articles": [{"article_number": 1, "title": "Mock"}]},
                    "api.semanticscholar.org": {"total": 1, "data": [{"paperId": "ss-1", "title": "Mock"}]},
                    "api.springernature.com": {"result": [{"total": "1"}], "records": [{"identifier": "sn-1", "title": "Mock"}]},
                    "www.ebi.ac.uk": {"hitCount": 1, "resultList": {"result": [{"source": "MED", "id": "1", "title": "Mock"}]}},
                }
                if provider == "eutils.ncbi.nlm.nih.gov":
                    if request.url.path.endswith("esearch.fcgi"):
                        return httpx.Response(200, json={"esearchresult": {"count": "1", "idlist": ["1"]}})
                    return httpx.Response(200, text="""<PubmedArticleSet><PubmedArticle>
                        <MedlineCitation><PMID>1</PMID><Article><ArticleTitle>Mock</ArticleTitle>
                        <Abstract><AbstractText>Original PubMed abstract</AbstractText></Abstract>
                        </Article></MedlineCitation></PubmedArticle></PubmedArticleSet>""")
                if provider == "export.arxiv.org":
                    return httpx.Response(200, text="""<feed xmlns="http://www.w3.org/2005/Atom"
                        xmlns:os="http://a9.com/-/spec/opensearch/1.1/"><os:totalResults>1</os:totalResults>
                        <entry><id>https://arxiv.org/abs/0000.00000</id><title>Mock</title></entry></feed>""")
                if provider in samples:
                    return httpx.Response(200, json=samples[provider])
            self.fail(f"unexpected provider {provider}")

        real_client = httpx.Client
        self.headers = {"X-LCR-Session": self.request("GET", "/api/health").json()["session"]}
        for target, value in [
            ("research.DATA", self.root / "data"), ("research.GATES", {p: Gate() for p in research.PROVIDERS}),
            ("research.records", {}), ("connections.profiles", {}), ("connections.states", {}),
            ("connections.remembered", {}), ("connections.validated", {}), ("exports.DESTINATIONS", {}),
        ]:
            package, name = target.split(".")
            replacement = patch.object({"research": research, "connections": connections, "exports": exports}[package], name, value)
            replacement.start()
            self.addCleanup(replacement.stop)
        replacement = patch.object(credential_files, "CONFIG", self.root / "credentials")
        replacement.start()
        self.addCleanup(replacement.stop)
        replacement = patch.object(connections, "secure_store", return_value=None)
        replacement.start()
        self.addCleanup(replacement.stop)
        replacement = patch.object(research.httpx, "Client", side_effect=lambda **kwargs: real_client(
            transport=httpx.MockTransport(mock_request), **kwargs))
        replacement.start()
        self.addCleanup(replacement.stop)

    def request(self, method, path, **options):
        async def send():
            transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 42000))
            async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8765") as client:
                request = asyncio.create_task(client.request(method, path, **options))
                while not request.done():
                    await asyncio.sleep(0.005)
                return await request
        return asyncio.run(send())

    def send(self, method, path, body=None, status=200):
        response = self.request(method, "/api" + path, json=body, headers=self.headers)
        self.assertEqual(response.status_code, status, response.text[:200] if response.status_code != status else "")
        return response

    def wait_for_run(self, identifier):
        end = monotonic() + 30
        while monotonic() < end:
            item = self.send("GET", f"/research/{identifier}/progress").json()
            if item["status"] != "executando":
                return item
            sleep(0.02)
        self.fail("run timed out")

    def test_end_to_end_and_history(self):
        registry = self.send("GET", "/providers").json()
        self.assertEqual(len(registry["providers"]), 31)
        self.assertIn("/api/research/{research_id}/retry", self.send("GET", "/openapi.json").json()["paths"])
        project = self.send("POST", "/projects", {"name": "Cienciometria"}, 201).json()
        question = self.send("POST", f"/projects/{project['id']}/questions", {"name": "Pergunta central"}, 201).json()
        root = self.root / "resultados"
        root.mkdir()
        folder = exports.authorize(root)
        initial = {"providers": ["crossref", "scopus"],
                   "profiles": {"scopus": {"api_key": "UNEXPORTED_SECRET", "remember": True}}}
        self.send("POST", "/connections/batch", initial)
        calls = len(self.calls)
        self.send("POST", "/connections/batch", {"providers": ["crossref"]})
        self.assertEqual(len(self.calls), calls)
        equations = [self.send("POST", "/research", {"name": f"Equacao-00{i}", "question": "Pergunta central",
                     "genericExpression": "robotics", "sources": ["crossref", "scopus"],
                     "mode": "full", "allow_approximate": True, "authorize_retention": True, "folder_id": folder["id"],
                     "project_id": project["id"], "question_id": question["id"]}).json()["id"]
                     for i in range(1, 5)]
        first, second, *_ = equations
        self.send("POST", f"/research/{first}/run", status=202)
        result = self.wait_for_run(first)
        self.assertEqual(result["status"], "parcial")
        self.assertEqual(result["progress"]["scopus"]["state"], "Permissão insuficiente")
        manifest = self.send("GET", f"/research/{first}/artifacts/manifest.json").json()
        self.assertEqual(set(manifest["consulted"]), {"scopus", "crossref"})
        self.assertNotIn("UNEXPORTED_SECRET", json.dumps(manifest))
        zip_content = self.send("GET", f"/research/{first}/artifacts/Todos-os-CSVs.zip").content
        with ZipFile(io.BytesIO(zip_content)) as bundle:
            self.assertEqual(bundle.namelist(), ["Crossref.csv"])
            csv_content = bundle.read("Crossref.csv")
            self.assertIn("' =1, café", csv_content.decode("utf-8-sig"))
            self.assertEqual(hashlib.sha256(csv_content).hexdigest(), manifest["files"]["Crossref.csv"]["sha256"])
        self.assertEqual(len(list(root.glob("Researches/*/Crossref/Resultados.xlsx"))), 1)
        self.assertEqual(self.send("GET", f"/research/{first}/artifacts/%2e%2e", status=404).status_code, 404)
        self.assertEqual(self.request("GET", "/api/providers", headers={"Origin": "https://example.test"}).status_code, 403)
        self.denied = False
        self.send("POST", f"/research/{second}/run", status=202)
        self.assertEqual(self.wait_for_run(second)["status"], "concluída")
        old_export = self.send("GET", f"/research/{first}/download/crossref/csv").content
        self.assertEqual(old_export, csv_content)
        count = len(self.calls)
        self.send("GET", f"/research/{first}/download/crossref/xlsx")
        self.assertEqual(len(self.calls), count)
        retry = self.send("POST", f"/research/{first}/retry", status=202).json()["id"]
        retried = self.wait_for_run(retry)
        self.assertEqual(retried["sources"], ["scopus"])
        self.assertEqual(retried["equation_id"], first)
        self.assertEqual(self.send("GET", f"/research/{first}/artifacts/Todos-os-CSVs.zip").content, zip_content)
        self.assertNotIn(b"UNEXPORTED_SECRET", (research.DATA / "research" / f"{first}.json").read_bytes())

    def test_search_adapters_and_dynamic_catalog(self):
        self.all_providers = True
        self.denied = False
        keys = ["scopus", "wos", "ieee_xplore", "springer_nature", "openalex", "nasa_ads", "springer_oa"]
        for provider in keys:
            self.send("POST", f"/connections/{provider}/configure", {"api_key": "SYNTHETIC_KEY"})
        catalog = {item["id"]: item for item in self.send("GET", "/providers").json()["providers"]}
        self.assertFalse(catalog["openalex"]["selectable"])
        self.assertTrue(catalog["arxiv"]["selectable"])
        self.assertFalse(catalog["arxiv"]["live_validated"])
        self.assertFalse(catalog["sciencedirect"]["selectable"])
        self.send("POST", "/research", {"name": "Blocked", "question": "Pergunta",
                  "sources": ["openalex"], "genericExpression": "robotics"}, status=409)
        for provider in ("openalex", "semantic_scholar", "pubmed", "europe_pmc", "nasa_ads", "springer_oa", "doaj", "plos", "jstage"):
            status = self.send("POST", f"/connections/{provider}/validate").json()
            self.assertTrue(status["metadata_validated"], (provider, status))
        catalog = {item["id"]: item for item in self.send("GET", "/providers").json()["providers"]}
        self.assertTrue(catalog["openalex"]["selectable"])
        self.assertTrue(catalog["openalex"]["live_validated"])
        identifier = self.send("POST", "/research", {"name": "Todos", "question": "Pergunta",
                               "sources": [p for p in research.PROVIDERS if p != "aps_harvest"], "mode": "full", "genericExpression": "robotics", "allow_approximate": True,
                               "authorize_retention": True}).json()["id"]
        self.send("POST", f"/research/{identifier}/run", status=202)
        item = self.wait_for_run(identifier)
        self.assertEqual(item["status"], "concluída", item["progress"])
        bundle = self.send("GET", f"/research/{identifier}/artifacts/Todos-os-CSVs.zip").content
        with ZipFile(io.BytesIO(bundle)) as archive:
            self.assertEqual(set(archive.namelist()), {name + ".csv" for p, name in exports.NAMES.items() if p != "aps_harvest"})

    def test_round_restores_pages_and_preserves_backoff(self):
        from openpyxl import load_workbook
        from backend.app.file_store import write_json

        self.pause_crossref = True
        self.denied = False
        self.send("POST", "/connections/scopus/configure", {"api_key": "SYNTHETIC_KEY"})
        folder = self.root / "results"
        folder.mkdir()
        folder_id = exports.authorize(folder)["id"]
        identifier = self.send("POST", "/research", {"name": "Round", "question": "Pergunta",
                               "sources": ["scopus", "crossref"], "mode": "full", "genericExpression": "robotics",
                               "allow_approximate": True, "authorize_retention": True, "folder_id": folder_id}).json()["id"]
        self.send("POST", f"/research/{identifier}/run", status=202)
        first = self.wait_for_run(identifier)
        self.assertEqual(first["progress"]["scopus"]["state"], "Concluída")
        self.assertEqual(first["progress"]["crossref"]["saved"], 1)
        self.assertEqual(first["progress"]["crossref"]["next_cursor"], "second")
        self.assertIsNotNone(first["progress"]["crossref"]["next_eligible_at"])
        self.assertEqual(len(list(folder.glob("Researches/*/Crossref/Resultados.xlsx"))), 1)
        self.send("POST", f"/research/{identifier}/round", status=409)
        write_json(research.backoff_path("crossref"), {"next_eligible": 0})
        research.GATES["crossref"] = Gate()
        research.records.clear()
        self.pause_crossref = False
        started = len(self.calls)
        self.send("POST", f"/research/{identifier}/round", status=202)
        final = self.wait_for_run(identifier)
        self.assertEqual(final["round"], 2)
        self.assertEqual(final["status"], "concluída")
        self.assertEqual(final["progress"]["crossref"]["saved"], 2)
        self.assertEqual([(host, params["cursor"]) for host, params in self.calls[started:]],
                         [("api.crossref.org", "second")])
        result = next(folder.glob("Researches/*/Crossref/Resultados.xlsx"))
        with result.open("rb") as source:
            workbook = load_workbook(source)
            self.assertEqual(workbook.active.max_row, 3)
            workbook.close()
        summary = self.send("GET", f"/research/{identifier}/artifacts/ControleAquisicao.xlsx").content
        self.assertIn("Controle", load_workbook(io.BytesIO(summary)).sheetnames)

    def test_unexpected_response_cancellation_and_path_replacement(self):
        root = self.root / "resultados"
        root.mkdir()
        folder = exports.authorize(root)
        root.rename(root.with_suffix(".old"))
        root.symlink_to(root.with_suffix(".old"), target_is_directory=True)
        self.hold = True
        item = self.send("POST", "/research", {"name": "teste", "question": "teste",
                         "sources": ["crossref"], "mode": "full", "genericExpression": "robotics", "allow_approximate": True,
                         "folder_id": folder["id"], "authorize_retention": True}).json()["id"]
        self.send("POST", f"/research/{item}/run", status=202)
        self.assertTrue(self.entered.wait(3))
        self.send("POST", f"/research/{item}/cancel")
        finished = self.wait_for_run(item)
        self.assertEqual(finished["status"], "cancelada")
        self.assertIn("storage_error", finished)
        self.assertEqual(list(root.iterdir()), [])
