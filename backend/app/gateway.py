import json
import os
import re
from dataclasses import dataclass
import httpx
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)

MAX_OUTPUT_TOKENS = 8192


def ollama_output_limit():
    """Read the local generation budget without changing cloud provider limits."""
    try:
        value = int(os.getenv("OLLAMA_MAX_OUTPUT_TOKENS", "16384"))
    except ValueError:
        return 16384
    return max(1024, min(value, 65536))


def ollama_web_context_limit():
    """Context window for Ollama calls that include web search."""
    try:
        value = int(os.getenv("OLLAMA_WEB_CONTEXT_TOKENS", "32768"))
    except ValueError:
        return 32768
    return max(8192, min(value, 131072))


def ollama_thinking_level(model, mode):
    # Named thinking levels are supported by GPT-OSS. Other models retain
    # their Ollama defaults, including models with boolean-only controls.
    if re.search(r"(?:^|/)gpt-oss(?=[:/@-]|$)", model, re.IGNORECASE):
        return "medium" if mode == "deep" else "low"
    return None

def stream_finished(kind, obj):
    """Recognize an explicit provider completion event."""
    if kind == "ollama":
        return obj.get("done") is True
    if kind == "anthropic":
        return obj.get("type") == "message_stop" or bool(obj.get("delta", {}).get("stop_reason"))
    if kind == "gemini":
        return any(c.get("finishReason") not in (None, "", "FINISH_REASON_UNSPECIFIED")
                   for c in obj.get("candidates", []))
    return any(c.get("finish_reason") for c in obj.get("choices", []))


class OutputLimitReached(RuntimeError):
    """The provider stopped because its output budget was exhausted."""

def output_limited(kind, obj):
    if kind == "ollama":
        return obj.get("done_reason") == "length"
    if kind == "anthropic":
        return obj.get("delta", {}).get("stop_reason") == "max_tokens"
    if kind == "gemini":
        return any(c.get("finishReason") == "MAX_TOKENS" for c in obj.get("candidates", []))
    return any(c.get("finish_reason") == "length" for c in obj.get("choices", []))

@dataclass(frozen=True)
class Provider:
    name: str
    base: str
    key_env: str = ""
    kind: str = "openai"

    @property
    def key(self):
        return os.getenv(self.key_env, "") if self.key_env else ""

    @property
    def configured(self):
        return not self.key_env or bool(self.key)

    def headers(self):
        if self.kind == "anthropic":
            return {"x-api-key": self.key, "anthropic-version": "2023-06-01"}
        if self.kind == "gemini":
            return {"x-goog-api-key": self.key}
        return {"Authorization": "Bearer " + self.key} if self.key else {}

    async def models(self, client):
        if not self.configured:
            raise ValueError("Not configured")
        if self.name == "sakana":
            return [{"id":"sakana-namazu","name":"Sakana Namazu"}]
        path = "/api/tags" if self.kind == "ollama" else "/models"
        r = await client.get(self.base + path, headers=self.headers())
        r.raise_for_status()
        data = r.json()
        if self.kind == "ollama":
            return [{"id": m["name"], "local": True} for m in data.get("models", [])]
        rows = data.get("models", []) if self.kind == "gemini" else data.get("data", [])
        result = []
        for m in rows:
            if self.kind == "gemini" and "generateContent" not in m.get("supportedGenerationMethods", []):
                continue
            ident = m.get("id") or m.get("name", "").removeprefix("models/")
            item = {"id": ident, "name": m.get("display_name") or m.get("displayName") or ident}
            if self.name == "openrouter":
                item.update(context=m.get("context_length"), pricing=m.get("pricing"),
                            capabilities=m.get("supported_parameters"), free=ident.endswith(":free"))
            if self.kind == "gemini":
                item.update(context=m.get("inputTokenLimit"), max_output=m.get("outputTokenLimit"))
            if ident:
                result.append(item)
        return result

    def request(self, model, messages, mode="standard", web_context=False):
        if not re.fullmatch(r"[a-zA-Z0-9_.:/@-]{1,180}", model) or ".." in model:
            raise ValueError("Invalid model ID")
        if self.name == "sakana" and model != "sakana-namazu":
            raise ValueError("Unsupported Sakana model")
        if self.kind == "ollama":
            body = {"model": model, "messages": messages, "stream": True,
                    "options": {"num_predict": ollama_output_limit()}}
            if web_context:
                context = ollama_web_context_limit()
                body["options"]["num_ctx"] = context
                body["options"]["num_predict"] = min(ollama_output_limit(), context // 2)
            thinking = ollama_thinking_level(model, mode)
            if thinking is not None:
                body["think"] = thinking
            return self.base + "/api/chat", body
        if self.kind == "anthropic":
            system = "\n".join(m["content"] for m in messages if m["role"] == "system")
            return self.base + "/messages", {"model": model, "system": system,
                "messages": [m for m in messages if m["role"] != "system"], "max_tokens": MAX_OUTPUT_TOKENS, "stream": True}
        if self.kind == "gemini":
            system = "\n".join(m["content"] for m in messages if m["role"] == "system")
            contents = [{"role": "model" if m["role"] == "assistant" else "user",
                         "parts": [{"text": m["content"]}]} for m in messages if m["role"] != "system"]
            return self.base + "/models/" + model + ":streamGenerateContent?alt=sse", {
                "systemInstruction": {"parts": [{"text": system}]}, "contents": contents,
                "generationConfig": {"maxOutputTokens": MAX_OUTPUT_TOKENS}}
        body = {"model": model, "messages": messages, "stream": True, "max_tokens": MAX_OUTPUT_TOKENS}
        if self.name in ("openai", "openrouter"):
            body["stream_options"] = {"include_usage": True}
        return self.base + "/chat/completions", body

    def decode(self, obj):
        if self.kind == "ollama":
            return obj.get("message", {}).get("content", ""), {
                "input": obj.get("prompt_eval_count"), "output": obj.get("eval_count")}
        if self.kind == "anthropic":
            delta = obj.get("delta", {})
            usage = obj.get("usage") or obj.get("message", {}).get("usage", {})
            return delta.get("text", ""), {"input": usage.get("input_tokens"), "output": usage.get("output_tokens")}
        if self.kind == "gemini":
            candidates = obj.get("candidates", [])
            parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
            u = obj.get("usageMetadata", {})
            return "".join(p.get("text", "") for p in parts if not p.get("thought")), {
                "input": u.get("promptTokenCount"), "output": u.get("candidatesTokenCount")}
        choices = obj.get("choices") or []
        u = obj.get("usage") or {}
        return (choices[0].get("delta", {}).get("content") or "") if choices else "", {
            "input": u.get("prompt_tokens"), "output": u.get("completion_tokens"), "cost": u.get("cost")}

    async def stream(self, model, messages, mode="standard", web_context=False):
        if not self.configured:
            raise ValueError("Provider is not configured")
        url, body = self.request(model, messages, mode, web_context)
        limited = False
        finished = False
        async with httpx.AsyncClient(timeout=httpx.Timeout(180, connect=10), follow_redirects=False) as client:
            async with client.stream("POST", url, headers=self.headers(), json=body) as response:
                if response.is_error:
                    raise RuntimeError(f"Provider HTTP {response.status_code}")
                async for line in response.aiter_lines():
                    if self.kind == "ollama":
                        if not line.strip():
                            continue
                        obj = json.loads(line)
                    else:
                        if not line.startswith("data:"):
                            continue
                        raw = line[5:].strip()
                        if raw == "[DONE]":
                            finished = True
                            break
                        obj = json.loads(raw)
                    if "error" in obj or obj.get("type") == "error":
                        raise RuntimeError("Provider stream error")
                    finished = finished or stream_finished(self.kind, obj)
                    limited = limited or output_limited(self.kind, obj)
                    yield self.decode(obj)
        if limited:
            raise OutputLimitReached("Provider output limit reached")
        if not finished:
            raise RuntimeError("Provider stream ended before completion")

PROVIDERS = {p.name: p for p in [
    Provider("ollama", (os.getenv("OLLAMA_BASE_URL") or "http://127.0.0.1:11434").rstrip("/"), kind="ollama"),
    Provider("openrouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    Provider("openai", "https://api.openai.com/v1", "OPENAI_API_KEY"),
    Provider("anthropic", "https://api.anthropic.com/v1", "ANTHROPIC_API_KEY", "anthropic"),
    Provider("gemini", "https://generativelanguage.googleapis.com/v1beta", "GEMINI_API_KEY", "gemini"),
    Provider("sakana", "https://api.sakana.ai/v1", "SAKANA_API_KEY")
]}
