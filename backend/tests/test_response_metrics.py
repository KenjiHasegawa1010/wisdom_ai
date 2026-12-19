import json
from fastapi.testclient import TestClient
from app import main
from app.gateway import PROVIDERS, OutputLimitReached

def test_response_time_persists_and_is_deleted(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB", tmp_path / "metrics.db")
    async def fake(self, model, messages, *, mode=None, web_context=None):
        yield "A perspective", {"input": 2, "output": 3}
    monkeypatch.setattr(type(PROVIDERS["ollama"]), "stream", fake)
    with TestClient(main.app) as client:
        response = client.post("/chat", json={"provider":"ollama","model":"test","content":"Hello"})
        events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
        cid = events[0]["conversation_id"]
        done = events[-1]
        assert done["done"] and done["elapsed_seconds"] >= 0
        messages = client.get("/conversations/" + cid).json()
        assert messages[-1]["elapsed_seconds"] == done["elapsed_seconds"]
        assert messages[0]["elapsed_seconds"] is None
        client.delete("/conversations/" + cid)
        with main.db() as db:
            assert db.execute("SELECT COUNT(*) FROM response_metrics").fetchone()[0] == 0

def test_partial_answer_is_saved_and_marked(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB", tmp_path / "partial.db")
    async def fake(self, model, messages, *, mode=None, web_context=None):
        yield "Partial answer", {"output": 8192}
        raise OutputLimitReached()
    monkeypatch.setattr(type(PROVIDERS["ollama"]), "stream", fake)
    with TestClient(main.app) as client:
        response = client.post("/chat", json={"provider":"ollama","model":"test","content":"Hello"})
        events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
        assert events[-1]["done"] and events[-1]["truncated"]
        messages = client.get("/conversations/" + events[0]["conversation_id"]).json()
        assert messages[-1]["content"] == "Partial answer" and messages[-1]["truncated"]
        assert client.get("/usage").json()[0]["status"] == "truncated"


def test_continuation_appends_to_original_answer(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB", tmp_path / "continuation.db")
    calls = []
    async def fake(self, model, messages, *, mode=None, web_context=None):
        calls.append(messages)
        if len(calls) == 1:
            yield "First part", {}
            raise OutputLimitReached()
        assert messages[-2]["content"] == "First part"
        assert "Continue" in messages[-1]["content"]
        yield " and the rest.", {}
    monkeypatch.setattr(type(PROVIDERS["ollama"]), "stream", fake)
    with TestClient(main.app) as client:
        body = {"provider":"ollama","model":"test","content":"Hello","mode":"deep"}
        # Use standard mode for the first request, then verify continuation skips deep analysis.
        body["mode"] = "standard"
        first = client.post("/chat", json=body)
        events = [json.loads(x[6:]) for x in first.text.splitlines() if x.startswith("data: ")]
        cid = events[0]["conversation_id"]
        message_id = events[-1]["message_id"]
        response = client.post("/chat", json={**body,"conversation_id":cid,"content":"Continue",
                                              "mode":"deep","continue_response":True})
        events = [json.loads(x[6:]) for x in response.text.splitlines() if x.startswith("data: ")]
        assert events[-1]["done"] and not events[-1]["truncated"]
        assert events[-1]["message_id"] == message_id
        rows = client.get("/conversations/" + cid).json()
        assert len(rows) == 2 and rows[-1]["content"] == "First part and the rest."
        assert not rows[-1]["truncated"] and len(calls) == 2
        assert client.post("/chat", json={**body,"conversation_id":cid,"continue_response":True}).status_code == 409
        assert client.post("/chat", json={**body,"continue_response":True}).status_code == 400


def test_failed_continuation_preserves_partial_answer(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB", tmp_path / "retry.db")
    calls = []
    async def fake(self, model, messages, *, mode=None, web_context=None):
        calls.append(1)
        if len(calls) == 1:
            yield "Partial", {}
            raise OutputLimitReached()
        raise RuntimeError("Provider unavailable")
    monkeypatch.setattr(type(PROVIDERS["ollama"]), "stream", fake)
    with TestClient(main.app) as client:
        body = {"provider":"ollama","model":"test","content":"Hello"}
        first = client.post("/chat", json=body)
        events = [json.loads(x[6:]) for x in first.text.splitlines() if x.startswith("data: ")]
        cid = events[0]["conversation_id"]
        client.post("/chat", json={**body,"conversation_id":cid,"continue_response":True})
        rows = client.get("/conversations/" + cid).json()
        assert len(rows) == 2 and rows[-1]["content"] == "Partial" and rows[-1]["truncated"]


def test_deep_analysis_limit_still_generates_final_answer(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB", tmp_path / "deep-limit.db")
    calls = []
    async def fake(self, model, messages, *, mode=None, web_context=None):
        calls.append(messages.copy())
        if len(calls) == 1:
            yield "A partial summary", {"output": 10}
            raise OutputLimitReached()
        yield "Final answer", {}
    monkeypatch.setattr(type(PROVIDERS["ollama"]), "stream", fake)
    with TestClient(main.app) as client:
        response = client.post("/chat", json={"provider":"ollama","model":"test","content":"Hello","mode":"deep"})
        events = [json.loads(x[6:]) for x in response.text.splitlines() if x.startswith("data: ")]
        assert events[-1]["done"]
        assert len(calls) == 2 and "A partial summary" in calls[1][-1]["content"]
        usage = client.get("/usage").json()
        assert any(row["request_type"] == "analysis" and row["status"] == "truncated" for row in usage)
