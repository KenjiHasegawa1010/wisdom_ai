from fastapi.testclient import TestClient
from app import main
from app.gateway import PROVIDERS

def test_answer_language(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB", tmp_path / "language.db")
    captured = []
    async def fake(self, model, messages, *, mode=None, web_context=None):
        captured.extend(messages)
        yield "こんにちは", {}
    monkeypatch.setattr(type(PROVIDERS["ollama"]), "stream", fake)
    with TestClient(main.app) as client:
        response = client.post("/chat", json={"provider":"ollama", "model":"test",
            "content":"Hello", "answer_language":"ja"})
        assert response.status_code == 200
        assert '"done": true' in response.text
        assert "Respond in Japanese" in captured[0]["content"]
        assert client.post("/chat", json={"provider":"ollama", "model":"test",
            "content":"Hello", "answer_language":"fr"}).status_code == 422
        assert client.post("/settings", json={"answer_language":"ja"}).status_code == 200
        assert client.get("/settings").json()["answer_language"] == "ja"
