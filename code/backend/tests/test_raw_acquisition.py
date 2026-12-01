import unittest
from threading import Event
from unittest.mock import patch

import httpx

from backend.app import connections, research
from backend.app.providers import europe_pmc, semantic_scholar


class RawAcquisition(unittest.TestCase):
    def test_test_mode_uses_configured_equation(self):
        self.assertEqual(research.query_for({"mode": "test", "scopusQuery": "TITLE(quantum)"}, "scopus"),
                         "TITLE(quantum)")
        with self.assertRaises(ValueError):
            research.query_for({"mode": "test", "genericExpression": ""}, "arxiv")

    def test_scopus_doi_detail_preserves_duplicates_and_missing_records(self):
        rows = [{"eid": "2-s2.0-1", "prism:doi": "10.5555/synthetic", "dc:title": "Title"}] * 2 + [{"dc:title": "No ID"}]
        calls = []
        def mock(request):
            calls.append(request)
            if request.url.path.endswith("/search/scopus"):
                return httpx.Response(200, json={"search-results": {"opensearch:totalResults": "3", "entry": rows}})
            self.assertEqual(request.url.path, "/content/abstract/doi/10.5555/synthetic")
            self.assertEqual(request.url.params["view"], "META_ABS")
            return httpx.Response(200, headers={"x-ratelimit-remaining": "9"}, json={
                "abstracts-retrieval-response": {"coredata": {"dc:description": "Original"}}})

        profile = connections.Profile(api_key="synthetic", allow_enrichment=True)
        item = {"id": "example", "mode": "test", "preserve_raw": True, "progress": {
            "scopus": {"query": "TITLE(quantum)", "limitations": [], "recovered": 0}}}
        with patch.object(research, "save"), patch.object(research.httpx, "Client", return_value=httpx.Client(transport=httpx.MockTransport(mock))):
            output = research.collect_provider(item, "scopus", profile, Event())
        self.assertEqual(len(output), 3)
        self.assertEqual(calls[0].url.params["query"], "TITLE(quantum)")
        self.assertEqual(output[0]["abstract"], "Original")
        self.assertEqual(output[0]["original_api_record"], rows[0])
        self.assertEqual(output[2]["metadata_status"], "missing_identifier")
        stats = item["progress"]["scopus"]["acquisition"]
        self.assertEqual(stats["abstract_same_provider_detail"], 2)
        self.assertEqual(stats["abstract_missing"], 1)
        self.assertEqual(stats["without_doi"], 1)
        audit = item["progress"]["scopus"]["endpoints"]
        self.assertIn("https://api.elsevier.com/content/abstract/doi/{doi}?view=META_ABS", audit)
        self.assertNotIn("10.5555/synthetic", str(audit))

    def test_scopus_401_retains_search_records_and_stops_detail(self):
        attempted = []
        def mock(request):
            if request.url.path.endswith("/search/scopus"):
                return httpx.Response(200, json={"search-results": {"opensearch:totalResults": "2", "entry": [
                    {"prism:doi": "10.5555/synthetic", "dc:title": "One"}, {"dc:title": "Two"}]}})
            attempted.append(request)
            return httpx.Response(401, json={"error": "SYNTHETIC_SECRET"})

        item = {"id": "example", "mode": "test", "progress": {
            "scopus": {"query": "TITLE(quantum)", "limitations": [], "recovered": 0}}}
        profile = connections.Profile(api_key="SYNTHETIC_SECRET", allow_enrichment=True)
        with patch.object(research, "save"), patch.object(research.httpx, "Client", return_value=httpx.Client(transport=httpx.MockTransport(mock))):
            rows = research.collect_provider(item, "scopus", profile, Event())
        progress = item["progress"]["scopus"]
        self.assertEqual(len(attempted), 1)
        self.assertEqual(len(rows), 2)
        self.assertEqual(progress["state"], "Concluída")
        self.assertEqual(progress["acquisition"]["failed_metadata_requests"], 1)
        self.assertEqual(progress["acquisition"]["abstract_missing"], 2)
        self.assertNotIn("SYNTHETIC_SECRET", str(progress))

    def test_same_provider_reference_pagination(self):
        def mock(request):
            if request.url.host == "api.semanticscholar.org":
                if request.url.params["offset"] == "0":
                    return httpx.Response(200, json={"data": [{"citedPaper": {"title": "One"}}], "next": 1})
                return httpx.Response(200, json={"data": [{"citedPaper": {"title": "Two"}}]})
            page = request.url.params["page"]
            return httpx.Response(200, json={"hitCount": 2, "referenceList": {"reference": [{"id": page}]}})
        with httpx.Client(transport=httpx.MockTransport(mock)) as client:
            s2, _ = semantic_scholar.references(client, None, {"source_record_id": "fixture"}, Event())
            epmc, _ = europe_pmc.references(client, None, {"source_record_id": "MED:123"}, Event())
        self.assertEqual(len(s2["references"]), 2)
        self.assertEqual(epmc["references"], [{"id": "1"}, {"id": "2"}])

    def test_scopus_validation_reports_partial_access(self):
        def mock(request):
            if request.url.path.endswith("/search/scopus"):
                return httpx.Response(200, json={"search-results": {"opensearch:totalResults": "1", "entry": [
                    {"prism:doi": "10.5555/synthetic", "dc:title": "Example"}]}})
            return httpx.Response(401)
        profile = connections.Profile(api_key="fixture", allow_enrichment=True)
        with patch.object(research.httpx, "Client", return_value=httpx.Client(transport=httpx.MockTransport(mock))):
            result = research.validate("scopus", profile)
        self.assertEqual(result["state"], "Conectado com limitações")
        self.assertEqual(result["reasons"], ["META_ABS: Credencial recusada pelo provedor."])

    def test_one_equation_adapts_to_every_provider(self):
        from backend.app.providers.query import adapt, parse

        expression = '("naturalistic decision making" OR sensemaking) AND ("artificial intelligence" OR support)'
        plan = {provider: adapt(parse(expression), provider) for provider in research.PROVIDERS}
        self.assertEqual({provider for provider, (_, warning) in plan.items() if warning},
                         {"crossref", "springer_nature"})
        self.assertIn('OR sensemaking', plan["ieee_xplore"][0])
        self.assertIn(' | sensemaking', plan["semantic_scholar"][0])
        self.assertIn('all:"naturalistic decision making"', plan["arxiv"][0])
        self.assertEqual(plan["crossref"][0], "naturalistic decision making sensemaking artificial intelligence support")
        item = {"mode": "test", "genericExpression": expression}
        with self.assertRaisesRegex(ValueError, "aproximadas"):
            research.query_for(item, "crossref")
        self.assertEqual(research.query_for({**item, "allow_approximate": True}, "crossref"), plan["crossref"][0])
        self.assertEqual(adapt(parse("quantum AND NOT animals"), "ieee_xplore"), ("(quantum NOT animals)", None))
        self.assertEqual(adapt(parse("quantum AND NOT animals"), "crossref")[0], "quantum")

    def test_publication_plans_are_native_and_arxiv_is_separate(self):
        from backend.app.providers.publication import plan
        self.assertEqual(plan('scopus', True).query('TITLE(quantum)'),
                         '(TITLE(quantum)) AND SRCTYPE(j) AND (DOCTYPE(ar) OR DOCTYPE(re))')
        self.assertEqual(plan('springer_nature', True).query('keyword: quantum'), 'type:Journal keyword: quantum')
        self.assertEqual(dict(plan('ieee_xplore', True).parameters), {'content_type': 'Journals'})
        self.assertEqual(dict(plan('crossref', True).parameters), {'filter': 'type:journal-article'})
        self.assertIn('Proceedings Paper', plan('wos', True).query('TS=(quantum)'))
        self.assertEqual(plan('arxiv', True).describe(), [])
        self.assertIn('pré-prints', plan('arxiv', False).limitation)
        self.assertEqual(plan('scopus', False).query('TITLE(quantum)'), 'TITLE(quantum)')

    def test_openalex_cursor_and_free_budget_guard(self):
        from backend.app.providers import openalex
        from backend.app.providers.common import ProviderError

        profile = connections.Profile(api_key="fixture")
        calls = []
        prepaid = 0

        def mock(request):
            calls.append(request.url.path)
            self.assertEqual(request.url.params["api_key"], "fixture")
            if request.url.path == "/rate-limit":
                return httpx.Response(200, json={"api_key": "fixture", "rate_limit": {"daily_budget_usd": 1,
                    "daily_remaining_usd": 0.7, "prepaid_balance_usd": prepaid, "endpoint_costs_usd": {"search": 0.001}}})
            if request.url.params["cursor"] == "second":
                return httpx.Response(200, json={"meta":{"count":2, "next_cursor":None},
                                                  "results":[{"title":"Second page"}]})
            self.assertEqual(request.url.params["cursor"], "*")
            self.assertEqual(request.url.params["filter"], openalex.JOURNALS)
            return httpx.Response(200, headers={"x-ratelimit-remaining": "100"}, json={"meta":{"count": 2, "next_cursor":"second"},
                "results": [{"title":"Fixture", "doi":"https://doi.org/10.5555/synthetic", "abstract_inverted_index": {"two":[1], "one":[0, 2]}}]})

        with httpx.Client(transport=httpx.MockTransport(mock)) as client:
            total, rows, cursor, quota = openalex.page(client, profile, "(quantum AND sensing)", "*", 1,
                                                        filters={"filter": openalex.JOURNALS})
            self.assertEqual((total, cursor), (2, "second"))
            self.assertEqual(openalex.normalize(rows[0])["abstract"], "one two one")
            self.assertEqual(openalex.normalize(rows[0])["doi"], "https://doi.org/10.5555/synthetic")
            self.assertNotIn("fixture", str(quota))
            _, page_two, end, _ = openalex.page(client, profile, "(quantum AND sensing)", cursor, 1,
                                                  filters={"filter": openalex.JOURNALS})
            self.assertEqual(page_two[0]["title"], "Second page")
            self.assertIsNone(end)
            prepaid = 0.01
            with self.assertRaises(ProviderError):
                openalex.page(client, profile, "quantum", "*", 1)
        self.assertEqual(calls, ["/rate-limit", "/works", "/rate-limit", "/works", "/rate-limit"])
