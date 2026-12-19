import json
import pytest
from fastapi.testclient import TestClient
from app import main
from app.gateway import PROVIDERS
from app.core import search

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB", tmp_path / "test.db")
    with TestClient(main.app) as client:
        yield client

def test_conversation_stream(client, monkeypatch):
    async def fake(self, model, messages, *, mode=None, web_context=None):
        yield "A useful perspective", {"input": 10, "output": 5}
    monkeypatch.setattr(type(PROVIDERS["ollama"]), "stream", fake)
    r = client.post("/chat", json={"provider":"ollama","model":"test","content":"Help me decide"})
    assert r.status_code == 200
    events = [json.loads(x[6:]) for x in r.text.splitlines() if x.startswith("data: ")]
    cid = events[0]["conversation_id"]
    assert events[-1]["done"]
    assert len(client.get("/conversations/" + cid).json()) == 2
    assert client.get("/usage").json()[0]["input"] == 10
    assert client.delete("/conversations/" + cid).status_code == 200
    assert client.get("/conversations").json() == []

def test_deep_two_calls(client, monkeypatch):
    calls = []
    async def fake(self, model, messages, *, mode=None, web_context=None):
        calls.append(model)
        yield "Summary", {"input": 1, "output": 2}
    monkeypatch.setattr(type(PROVIDERS["ollama"]), "stream", fake)
    r = client.post("/chat", json={"provider":"ollama","model":"test","content":"Decision","mode":"deep"})
    assert '"done": true' in r.text
    assert calls == ["test", "test"]
    assert len(client.get("/usage").json()) == 2

def test_validation(client):
    assert client.post("/chat", json={"provider":"missing","model":"x","content":"hi"}).status_code == 400
    assert client.post("/chat", json={"provider":"ollama","model":"../x","content":"hi"}).status_code == 422
    assert client.post("/settings", json={"api_key":"no"}).status_code == 422
    assert client.post("/settings", json={"language":"ja"}).status_code == 200
    assert client.get("/settings").json()["language"] == "ja"

def test_gateway_formats():
    for p in PROVIDERS.values():
        url, payload = p.request("sakana-namazu" if p.name == "sakana" else "test-model", [{"role":"system","content":"system"},{"role":"user","content":"hi"}])
        assert url.startswith("http")
        assert payload
        with pytest.raises(ValueError):
            p.request("../bad", [])

def test_knowledge():
    assert search("Analects", 3)

def test_tone_selection(client, monkeypatch):
    prompts = []
    async def fake(self, model, messages, *, mode=None, web_context=None):
        prompts.append(messages[0]["content"])
        yield "Response", {}
    monkeypatch.setattr(type(PROVIDERS["ollama"]), "stream", fake)
    for tone in ("formal", "balanced", "friendly"):
        assert client.post("/settings", json={"tone": tone}).status_code == 200
        assert client.get("/settings").json()["tone"] == tone
        response = client.post("/chat", json={"provider": "ollama", "model": "test", "content": "Hello", "tone": tone})
        assert '"done": true' in response.text
    assert len(set(prompts)) == 3
    assert client.post("/settings", json={"tone": "invalid"}).status_code == 422
    assert client.post("/chat", json={"provider": "ollama", "model": "test", "content": "Hello", "tone": "invalid"}).status_code == 422
