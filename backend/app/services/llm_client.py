"""多 Provider 异步流式客户端。

支持：
- openai_compatible：/v1/chat/completions（New-API / One-API / Ollama / vLLM / LM Studio 等）
- anthropic_compatible：/v1/messages
- gemini：Google Generative Language API（/v1beta/models/{model}:streamGenerateContent?alt=sse）

密钥只在后端使用，绝不随响应返回前端。
"""
from __future__ import annotations

import ipaddress
import json
import time
from dataclasses import dataclass, field
from typing import Any, AsyncIterator
from urllib.parse import urlparse

import httpx

from ..schemas import Protocol


def is_local_or_private_endpoint(base_url: str) -> bool:
    """判断 Provider 的 Base URL 是否指向本地或 RFC1918 内网地址。"""
    raw = (base_url or "").strip()
    if not raw:
        return False
    if "://" not in raw:
        raw = f"http://{raw}"
    try:
        parsed = urlparse(raw)
        host = (parsed.hostname or "").strip().lower()
    except Exception:  # noqa: BLE001
        return False
    if not host:
        return False
    if host in {"localhost", "host.docker.internal", "127.0.0.1", "::1"}:
        return True
    if host.endswith(".local") or host.endswith(".lan") or host.endswith(".internal"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_loopback or ip.is_private or ip.is_link_local
    except ValueError:
        return False


class LLMError(Exception):
    def __init__(self, message: str, *, status: int | None = None, hint: str = ""):
        super().__init__(message)
        self.message = message
        self.status = status
        self.hint = hint

    def to_dict(self) -> dict[str, Any]:
        return {"message": self.message, "status": self.status, "hint": self.hint}


def mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "*" * len(key)
    return f"{key[:4]}****{key[-4:]}"


def normalize_base_url(base_url: str, protocol: Protocol = "openai_compatible") -> str:
    """把用户填的 Base URL 归一化。

    - openai / anthropic：已包含 /v1 或已指向具体端点 → 原样使用，否则补 /v1
    - gemini：已包含 /v1beta、/v1、/v1alpha 或已指向 :generateContent → 原样使用，否则补 /v1beta
    """
    url = base_url.strip().rstrip("/")
    lowered = url.lower()
    if protocol == "gemini":
        if lowered.endswith(":streamgeneratecontent") or lowered.endswith(":generatecontent"):
            return url
        tail = url.rsplit("/", 1)[-1].lower()
        if tail in {"v1", "v1beta", "v1alpha"}:
            return url
        return f"{url}/v1beta"
    if lowered.endswith("/chat/completions") or lowered.endswith("/messages"):
        return url
    if re_endswith_v1(url):
        return url
    return f"{url}/v1"


def re_endswith_v1(url: str) -> bool:
    tail = url.rsplit("/", 1)[-1].lower()
    return tail in {"v1", "v1beta", "api"}


def _headers(provider: dict[str, Any]) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    key = (provider.get("api_key") or "").strip()
    protocol = provider.get("protocol", "openai_compatible")
    if protocol == "anthropic_compatible":
        headers["anthropic-version"] = "2023-06-01"
        if key:
            headers["x-api-key"] = key
    elif protocol == "gemini":
        if key:
            headers["x-goog-api-key"] = key
    else:
        if key:
            headers["Authorization"] = f"Bearer {key}"
    extra = provider.get("extra_headers") or {}
    if isinstance(extra, str):
        try:
            extra = json.loads(extra or "{}")
        except json.JSONDecodeError:
            extra = {}
    for k, v in extra.items():
        headers[str(k)] = str(v)
    return headers


def _upstream_detail(body: str) -> str:
    """从上游错误体里取出可读信息（Gemini / OpenAI / FastAPI 各自格式不同）。"""
    try:
        data = json.loads(body)
    except Exception:  # noqa: BLE001
        return ""
    if not isinstance(data, dict):
        return ""
    err = data.get("error")
    if isinstance(err, dict) and err.get("message"):
        return str(err["message"])
    if isinstance(err, str):
        return err
    if isinstance(data.get("detail"), str):
        return data["detail"]
    return ""


def _diagnose(status: int, body: str, protocol: str | None = None) -> str:
    detail = _upstream_detail(body)
    suffix = f"（上游：{detail}）" if detail else ""
    if status in (401, 403):
        if protocol == "gemini":
            return "Gemini 鉴权失败：需要有效的 API Key（Google AI Studio），或该 Key 无此模型权限。" + suffix
        if status == 401:
            return "鉴权失败：API Key 不正确或网关要求了额外 Header。" + suffix
        return "被拒绝：Key 无该模型权限，或网关有 IP 白名单 / 令牌分组限制。" + suffix
    if status == 404:
        if protocol == "gemini":
            return "路径或模型不存在：确认 Base URL（默认补 /v1beta）与模型 ID（如 gemini-2.5-pro）。" + suffix
        return "路径不存在：请确认 Base URL 是否需要带 /v1，或模型 ID 是否写错。" + suffix
    if status == 429:
        return "被限流：网关并发或额度用尽，稍后重试。" + suffix
    if status >= 500:
        return "上游服务端错误：检查模型服务是否存活、是否 OOM。" + suffix
    snippet = detail or body[:200].replace("\n", " ")
    return f"上游返回异常：{snippet}"


@dataclass
class TestResult:
    ok: bool
    status: int | None = None
    latency_ms: float = 0.0
    model_count: int | None = None
    error: str = ""
    hint: str = ""


async def test_connection(provider: dict[str, Any]) -> TestResult:
    protocol = provider.get("protocol", "openai_compatible")
    base = normalize_base_url(provider["base_url"], protocol)
    url = f"{base}/models"
    timeout = float(provider.get("timeout_sec") or 120)
    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=min(timeout, 30.0)) as client:
            resp = await client.get(url, headers=_headers(provider))
        latency = round((time.perf_counter() - started) * 1000, 1)
        if resp.status_code >= 400:
            return TestResult(
                ok=False,
                status=resp.status_code,
                latency_ms=latency,
                error=f"HTTP {resp.status_code}",
                hint=_diagnose(resp.status_code, resp.text, protocol),
            )
        count = None
        try:
            payload = resp.json()
            if isinstance(payload, dict):
                if protocol == "gemini":
                    models = payload.get("models")
                    count = len(models) if isinstance(models, list) else None
                else:
                    data = payload.get("data")
                    count = len(data) if isinstance(data, list) else None
        except Exception:  # noqa: BLE001
            pass
        return TestResult(ok=True, status=resp.status_code, latency_ms=latency, model_count=count)
    except httpx.ConnectError as exc:
        return TestResult(ok=False, error="连接失败", hint=f"无法连到 {url}：{exc}。检查 IP/端口、防火墙，以及容器能否访问宿主机。")
    except httpx.ReadTimeout:
        return TestResult(ok=False, error="超时", hint=f"请求 {url} 超时。")
    except Exception as exc:  # noqa: BLE001
        return TestResult(ok=False, error=type(exc).__name__, hint=str(exc))


async def fetch_models(provider: dict[str, Any]) -> list[dict[str, Any]]:
    protocol = provider.get("protocol", "openai_compatible")
    base = normalize_base_url(provider["base_url"], protocol)
    url = f"{base}/models"
    timeout = float(provider.get("timeout_sec") or 120)
    async with httpx.AsyncClient(timeout=min(timeout, 60.0)) as client:
        resp = await client.get(url, headers=_headers(provider))
    if resp.status_code >= 400:
        raise LLMError(
            f"拉取模型列表失败（HTTP {resp.status_code}）",
            status=resp.status_code,
            hint=_diagnose(resp.status_code, resp.text, protocol),
        )
    payload = resp.json()

    if protocol == "gemini":
        items = payload.get("models") if isinstance(payload, dict) else None
        if not isinstance(items, list):
            raise LLMError("上游返回格式无法解析", hint='期望 `{"models": [{"name": "models/gemini-2.5-pro"}]}`')
        models: list[dict[str, Any]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "")
            if not name:
                continue
            methods = item.get("supportedGenerationMethods")
            if isinstance(methods, list) and "generateContent" not in methods:
                continue
            models.append(
                {
                    "model_id": name[7:] if name.startswith("models/") else name,
                    "owned_by": "google",
                }
            )
        return models

    data = payload.get("data") if isinstance(payload, dict) else payload
    if not isinstance(data, list):
        raise LLMError("上游返回格式无法解析", hint="期望 `{\"data\": [{\"id\": \"...\"}]}`")
    models = []
    for item in data:
        if isinstance(item, dict) and item.get("id"):
            models.append({"model_id": str(item["id"]), "owned_by": item.get("owned_by", "")})
        elif isinstance(item, str):
            models.append({"model_id": item, "owned_by": ""})
    return models


@dataclass
class StreamStats:
    ttft_ms: float | None = None          # 首个正文 token 到达时间
    first_token_ms: float | None = None    # 首个任意 token（含思考过程）到达时间
    latency_ms: float = 0.0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    raw_usage: dict[str, Any] = field(default_factory=dict)


async def stream_chat(
    *,
    provider: dict[str, Any],
    model_id: str,
    system: str,
    user: str,
    params: dict[str, Any] | None = None,
) -> AsyncIterator[tuple[str, str, StreamStats | None]]:
    """产出 (kind, text, stats_or_None)。

    kind ∈ {"content", "reasoning"}：思考型模型的 `reasoning_content` / thinking_delta
    单独以 "reasoning" 产出，不会混进产物正文。流结束时最后一条的 stats 非空。
    """
    params = dict(params or {})
    protocol = provider.get("protocol", "openai_compatible")
    base = normalize_base_url(provider["base_url"], protocol)
    timeout = float(provider.get("timeout_sec") or 120)
    stream_enabled = params.pop("stream", True)
    stats = StreamStats()
    started = time.perf_counter()

    if protocol == "anthropic_compatible":
        url = f"{base}/messages"
        body: dict[str, Any] = {
            "model": model_id,
            "system": system,
            "messages": [{"role": "user", "content": user}],
            "max_tokens": int(params.pop("max_tokens", 4096)),
            "stream": bool(stream_enabled),
        }
        if "temperature" in params:
            body["temperature"] = params.pop("temperature")
        body.update({k: v for k, v in params.items() if k not in {"stream"}})
    elif protocol == "gemini":
        mid = model_id[7:] if model_id.startswith("models/") else model_id
        action = "streamGenerateContent" if stream_enabled else "generateContent"
        url = f"{base}/models/{mid}:{action}"
        if stream_enabled:
            url += "?alt=sse"
        gen: dict[str, Any] = {}
        if "temperature" in params:
            gen["temperature"] = params.pop("temperature")
        if "max_tokens" in params:
            gen["maxOutputTokens"] = params.pop("max_tokens")
        for src, dst in (("top_p", "topP"), ("top_k", "topK"), ("stop", "stopSequences")):
            if src in params:
                gen[dst] = params.pop(src)
        if "thinking_budget" in params:
            gen["thinkingConfig"] = {"thinkingBudget": params.pop("thinking_budget")}
        body = {
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "systemInstruction": {"parts": [{"text": system}]},
        }
        if gen:
            body["generationConfig"] = gen
        # 其余未知参数一律忽略：Gemini 对多余字段会直接返回 400
    else:
        url = f"{base}/chat/completions"
        body = {
            "model": model_id,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": bool(stream_enabled),
        }
        if stream_enabled:
            body["stream_options"] = {"include_usage": True}
        body.update(params)

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=15.0)) as client:
            if not stream_enabled:
                resp = await client.post(url, headers=_headers(provider), json=body)
                if resp.status_code >= 400:
                    raise LLMError(
                        f"模型请求失败（HTTP {resp.status_code}）",
                        status=resp.status_code,
                        hint=_diagnose(resp.status_code, resp.text, protocol),
                    )
                payload = resp.json()
                text = _extract_nonstream_text(payload, protocol)
                stats.latency_ms = round((time.perf_counter() - started) * 1000, 1)
                stats.ttft_ms = stats.latency_ms
                stats.first_token_ms = stats.latency_ms
                usage = _usage_of(payload, protocol)
                stats.raw_usage = usage
                stats.prompt_tokens = usage.get("prompt_tokens") or usage.get("input_tokens")
                stats.completion_tokens = usage.get("completion_tokens") or usage.get("output_tokens")
                yield "content", text, stats
                return

            async with client.stream("POST", url, headers=_headers(provider), json=body) as resp:
                if resp.status_code >= 400:
                    raw = (await resp.aread()).decode("utf-8", "replace")
                    raise LLMError(
                        f"模型请求失败（HTTP {resp.status_code}）",
                        status=resp.status_code,
                        hint=_diagnose(resp.status_code, raw, protocol),
                    )
                async for line in resp.aiter_lines():
                    if not line:
                        continue
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(chunk, dict) and chunk.get("error"):
                        err = chunk["error"]
                        message = err.get("message") if isinstance(err, dict) else str(err)
                        raise LLMError(
                            f"模型返回错误：{message}",
                            hint=_diagnose(400, json.dumps(chunk, ensure_ascii=False), protocol),
                        )
                    if protocol == "anthropic_compatible":
                        content, reasoning, usage = _extract_anthropic_delta(chunk)
                    elif protocol == "gemini":
                        content, reasoning, usage = _extract_gemini_delta(chunk)
                    else:
                        content, reasoning, usage = _extract_openai_delta(chunk)
                    if usage:
                        stats.raw_usage = usage
                        stats.prompt_tokens = usage.get("prompt_tokens") or usage.get("input_tokens")
                        stats.completion_tokens = usage.get("completion_tokens") or usage.get("output_tokens")
                    if reasoning:
                        if stats.first_token_ms is None:
                            stats.first_token_ms = round((time.perf_counter() - started) * 1000, 1)
                        yield "reasoning", reasoning, None
                    if content:
                        now_ms = round((time.perf_counter() - started) * 1000, 1)
                        if stats.first_token_ms is None:
                            stats.first_token_ms = now_ms
                        if stats.ttft_ms is None:
                            stats.ttft_ms = now_ms
                        yield "content", content, None
    except httpx.ConnectError as exc:
        raise LLMError("连接模型服务失败", hint=f"无法连到 {url}：{exc}。检查 IP/端口与防火墙。") from exc
    except httpx.ReadTimeout as exc:
        raise LLMError("模型响应超时", hint=f"{url} 超过 {timeout}s 未返回，可调大该 Provider 的超时时间。") from exc
    except LLMError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise LLMError(f"模型调用异常：{type(exc).__name__}", hint=str(exc)) from exc

    stats.latency_ms = round((time.perf_counter() - started) * 1000, 1)
    yield "content", "", stats


def _extract_openai_delta(chunk: dict[str, Any]) -> tuple[str, str, dict[str, Any] | None]:
    usage = chunk.get("usage") if isinstance(chunk, dict) else None
    choices = chunk.get("choices") or []
    if not choices:
        return "", "", usage if isinstance(usage, dict) else None
    delta = choices[0].get("delta") or {}
    content = delta.get("content")
    if isinstance(content, list):  # 少数网关返回分段数组
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    reasoning = delta.get("reasoning_content") or delta.get("reasoning") or ""
    if isinstance(reasoning, list):
        reasoning = "".join(part.get("text", "") for part in reasoning if isinstance(part, dict))
    return (content or ""), (reasoning or ""), usage if isinstance(usage, dict) else None


def _extract_anthropic_delta(chunk: dict[str, Any]) -> tuple[str, str, dict[str, Any] | None]:
    ctype = chunk.get("type")
    if ctype == "content_block_delta":
        delta = chunk.get("delta") or {}
        dtype = delta.get("type")
        if dtype == "thinking_delta":
            return "", delta.get("thinking", "") or "", None
        if dtype == "signature_delta":
            return "", "", None
        return delta.get("text", "") or "", "", None
    if ctype in {"message_start", "message_delta"}:
        usage = chunk.get("message", {}).get("usage") if ctype == "message_start" else chunk.get("usage")
        return "", "", usage if isinstance(usage, dict) else None
    return "", "", None


def _extract_gemini_delta(chunk: dict[str, Any]) -> tuple[str, str, dict[str, Any] | None]:
    """Gemini 流式分片：parts[].thought=true 是思考过程，其余是正文。"""
    usage = None
    meta = chunk.get("usageMetadata")
    if isinstance(meta, dict):
        usage = {
            "prompt_tokens": meta.get("promptTokenCount"),
            "completion_tokens": meta.get("candidatesTokenCount"),
            "total_tokens": meta.get("totalTokenCount"),
        }
    content = ""
    reasoning = ""
    candidates = chunk.get("candidates") or []
    if candidates and isinstance(candidates[0], dict):
        parts = (candidates[0].get("content") or {}).get("parts") or []
        for part in parts:
            if not isinstance(part, dict):
                continue
            text = part.get("text") or ""
            if not text:
                continue
            if part.get("thought"):
                reasoning += text
            else:
                content += text
    return content, reasoning, usage


def _usage_of(payload: dict[str, Any], protocol: str) -> dict[str, Any]:
    if protocol == "gemini":
        meta = payload.get("usageMetadata") or {}
        if isinstance(meta, dict):
            return {
                "prompt_tokens": meta.get("promptTokenCount"),
                "completion_tokens": meta.get("candidatesTokenCount"),
                "total_tokens": meta.get("totalTokenCount"),
            }
        return {}
    return payload.get("usage") or {}


def _extract_nonstream_text(payload: dict[str, Any], protocol: str) -> str:
    if protocol == "anthropic_compatible":
        blocks = payload.get("content") or []
        return "".join(b.get("text", "") for b in blocks if isinstance(b, dict))
    if protocol == "gemini":
        candidates = payload.get("candidates") or []
        if not candidates or not isinstance(candidates[0], dict):
            return ""
        parts = (candidates[0].get("content") or {}).get("parts") or []
        return "".join(
            p.get("text", "")
            for p in parts
            if isinstance(p, dict) and not p.get("thought")
        )
    choices = payload.get("choices") or []
    if not choices:
        return ""
    message = choices[0].get("message") or {}
    content = message.get("content")
    if isinstance(content, list):
        return "".join(p.get("text", "") for p in content if isinstance(p, dict))
    return content or ""
