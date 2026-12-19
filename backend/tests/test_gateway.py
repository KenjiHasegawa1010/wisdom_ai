import asyncio
import json
import httpx
import pytest
from app.gateway import PROVIDERS, MAX_OUTPUT_TOKENS, OutputLimitReached

@pytest.mark.parametrize("name,wire,expected", [
    ("ollama", '{"message":{"content":"hello"},"prompt_eval_count":3,"eval_count":2}\n', "hello"),
    ("openai", 'data: {"choices":[{"delta":{"content":"hello"}}]}\n\ndata: [DONE]\n', "hello"),
    ("openrouter", 'data: {"choices":[{"delta":{"content":"hello"}}]}\n\n', "hello"),
    ("anthropic", 'data: {"type":"content_block_delta","delta":{"text":"hello"}}\n\n', "hello"),
    ("gemini", 'data: {"candidates":[{"content":{"parts":[{"text":"hello"}]}}]}\n\n', "hello"),
    ("sakana", 'data: {"choices":[{"delta":{"content":"hello"}}]}\n\n', "hello")
])
def test_stream_decoding(monkeypatch, name, wire, expected):
    for p in PROVIDERS.values():
        if p.key_env:
            monkeypatch.setenv(p.key_env, "test-only")
    endings = {
        "ollama": '{"done":true}\n',
        "openai": "",
        "openrouter": 'data: {"choices":[{"finish_reason":"stop"}]}\n\n',
        "anthropic": 'data: {"type":"message_stop"}\n\n',
        "gemini": 'data: {"candidates":[{"finishReason":"STOP"}]}\n\n',
        "sakana": 'data: {"choices":[{"finish_reason":"stop"}]}\n\n',
    }
    wire += endings[name]
    original = httpx.AsyncClient
    def factory(**kwargs):
        return original(transport=httpx.MockTransport(lambda request: httpx.Response(200, text=wire)), **kwargs)
    monkeypatch.setattr(httpx, "AsyncClient", factory)
    async def run():
        chunks = []
        async for text, usage in PROVIDERS[name].stream("sakana-namazu" if name == "sakana" else "test-model", [{"role":"user","content":"hi"}]):
            chunks.append(text)
        return "".join(chunks)
    assert asyncio.run(run()) == expected

def test_http_error_sanitized(monkeypatch):
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(
        transport=httpx.MockTransport(lambda request: httpx.Response(401, text="sensitive")), **kw))
    async def run():
        async for _ in PROVIDERS["ollama"].stream("test", [{"role":"user","content":"hi"}]):
            pass
    with pytest.raises(RuntimeError, match="Provider HTTP 401"):
        asyncio.run(run())

@pytest.mark.parametrize("name,wire", [
    ("ollama", '{"message":{"content":"partial"},"done":true,"done_reason":"length"}\n'),
    ("openai", 'data: {"choices":[{"delta":{"content":"partial"},"finish_reason":"length"}]}\n\ndata: [DONE]\n'),
    ("openrouter", 'data: {"choices":[{"delta":{"content":"partial"},"finish_reason":"length"}]}\n\n'),
    ("anthropic", 'data: {"type":"message_delta","delta":{"stop_reason":"max_tokens"}}\n\n'),
    ("gemini", 'data: {"candidates":[{"finishReason":"MAX_TOKENS"}]}\n\n'),
    ("sakana", 'data: {"choices":[{"delta":{},"finish_reason":"length"}]}\n\n')
])
def test_output_limit_detected(monkeypatch, name, wire):
    p = PROVIDERS[name]
    if p.key_env:
        monkeypatch.setenv(p.key_env, "test-only")
    monkeypatch.setenv("OLLAMA_MAX_OUTPUT_TOKENS", "16384")
    _, body = p.request("sakana-namazu" if name == "sakana" else "test", [])
    if name == "ollama":
        assert body["options"]["num_predict"] == 16384
    elif name == "gemini":
        assert body["generationConfig"]["maxOutputTokens"] == MAX_OUTPUT_TOKENS
    else:
        assert body["max_tokens"] == MAX_OUTPUT_TOKENS
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, text=wire)), **kw))
    async def run():
        async for _ in p.stream("sakana-namazu" if name == "sakana" else "test", []):
            pass
    with pytest.raises(OutputLimitReached):
        asyncio.run(run())


@pytest.mark.parametrize("name", ["ollama", "openai", "openrouter", "anthropic", "gemini", "sakana"])
def test_unfinished_stream_is_not_reported_as_complete(monkeypatch, name):
    provider = PROVIDERS[name]
    if provider.key_env:
        monkeypatch.setenv(provider.key_env, "test-only")
    if name == "ollama":
        wire = '{"message":{"content":"partial"}}\n'
    elif name == "anthropic":
        wire = 'data: {"type":"content_block_delta","delta":{"text":"partial"}}\n\n'
    elif name == "gemini":
        wire = 'data: {"candidates":[{"content":{"parts":[{"text":"partial"}]}}]}\n\n'
    else:
        wire = 'data: {"choices":[{"delta":{"content":"partial"}}]}\n\n'
    client_type = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: client_type(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, text=wire)), **kw))
    async def run():
        async for _ in provider.stream("sakana-namazu" if name == "sakana" else "test", []):
            pass
    with pytest.raises(RuntimeError, match="ended before completion"):
        asyncio.run(run())
