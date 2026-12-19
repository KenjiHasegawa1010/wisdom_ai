import json
import asyncio
import httpx
from fastapi.testclient import TestClient
from app import main, web_research
from app.gateway import PROVIDERS


def test_web_search_opt_in_and_sources(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB", tmp_path / "test.db")
    with TestClient(main.app) as client:
        assert client.get("/web-search/status").json() == {"configured": True}
        body = {"provider": "ollama", "model": "test", "content": "learning", "web_search": True}
        async def retrieve(query, language):
            return [{"id":"web.1","title":"Research","url":"https://example.edu/article",
                     "excerpt":"A useful finding","retrieved_at":"2026-12-17T00:00:00+00:00"}]
        async def stream(self, model, messages, *, mode=None, web_context=None):
            assert "A useful finding" in messages[0]["content"]
            yield "Answer [web.1]", {}
        monkeypatch.setattr(web_research, "retrieve", retrieve)
        monkeypatch.setattr(type(PROVIDERS["ollama"]), "stream", stream)
        response = client.post("/chat", json=body)
        events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
        assert events[-1]["done"]
        cid = events[0]["conversation_id"]
        assert client.get("/conversations/" + cid).json()[-1]["sources"][0]["id"] == "web.1"


def test_filter_search_results():
    sources = web_research.select_sources({"web":{"results":[
        {"url":"javascript:alert(1)","description":"bad"},
        {"url":"https://example.edu/a","title":"<b>Study</b>","description":"Useful &amp; clear"},
        {"url":"https://example.edu/a","description":"duplicate"}]}})
    assert len(sources) == 1
    assert sources[0]["title"] == "Study"
    assert sources[0]["excerpt"] == "Useful & clear"


def test_free_sources_without_key(monkeypatch):
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    requests = []

    def handle(request):
        requests.append(request)
        if request.url.host == "api.openalex.org":
            return httpx.Response(200, json={"results": [{
                "id": "https://openalex.org/W123", "display_name": "Learning",
                "abstract_inverted_index": {"learning": [1], "About": [0]}
            }]})
        return httpx.Response(200, json={"query": {"pages": {"1": {
            "title": "Learning", "fullurl": "https://en.wikipedia.org/wiki/Learning",
            "extract": "An introduction", "index": 1
        }}}})

    client_type = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client_type(
        transport=httpx.MockTransport(handle), **kwargs))
    sources = asyncio.run(web_research.retrieve("learning", "en"))
    assert len(sources) == 2
    assert sources[0]["excerpt"] == "About learning"
    assert {r.url.host for r in requests} == {"api.openalex.org", "en.wikipedia.org"}
    assert all("api_key" not in r.url.params for r in requests)


def test_one_source_can_fail(monkeypatch):
    def handle(request):
        if request.url.host == "api.openalex.org":
            return httpx.Response(503)
        return httpx.Response(200, json={"query": {"pages": {"1": {
            "title": "Learning", "fullurl": "https://en.wikipedia.org/wiki/Learning",
            "extract": "An introduction"
        }}}})

    client_type = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client_type(
        transport=httpx.MockTransport(handle), **kwargs))
    sources = asyncio.run(web_research.retrieve("learning", "en"))
    assert len(sources) == 1
    assert sources[0]["url"].startswith("https://en.wikipedia.org/")


def test_unknown_conversation_does_not_send_web_query(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB", tmp_path / "missing.db")
    async def retrieve(query, language):
        raise AssertionError("Web search must not run for an unknown conversation")
    monkeypatch.setattr(web_research, "retrieve", retrieve)
    with TestClient(main.app) as client:
        response = client.post("/chat", json={"provider":"ollama","model":"test","content":"private",
                                               "conversation_id":"missing","web_search":True})
        assert response.status_code == 404


def test_malformed_web_urls_are_skipped():
    sources = web_research.select_sources({"web":{"results":[
        {"url":"https://[broken","description":"bad"},
        {"url":"https://example.org:bad","description":"bad"},
        {"url":"https://user@example.org","description":"bad"},
        {"url":"https://example.org/good","description":"good"}]}})
    assert [source["url"] for source in sources] == ["https://example.org/good"]
