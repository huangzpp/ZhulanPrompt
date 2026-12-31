"""多协议客户端验收测试（无网络，使用 httpx MockTransport）。

覆盖 openai_compatible / anthropic_compatible / gemini 三种协议的
URL 归一化、鉴权头、请求体、流式解析（含思考过程）、非流式、模型列表与错误诊断。

运行：``python backend/tests/test_llm_client.py``
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx  # noqa: E402

from app.services import llm_client  # noqa: E402

PASSED = 0
FAILED: list[str] = []


def verify(ok: bool, message: str) -> None:
    global PASSED
    if ok:
        PASSED += 1
    else:
        FAILED.append(message)
        print("FAIL", message)


class _Shim:
    """把 llm_client 里的 httpx 换成带 MockTransport 的版本，并记录请求。"""

    Timeout = httpx.Timeout
    ConnectError = httpx.ConnectError
    ReadTimeout = httpx.ReadTimeout

    def __init__(self, handler):
        self.handler = handler
        self.requests: list[httpx.Request] = []

    def AsyncClient(self, **kwargs):  # noqa: N802
        shim = self

        def wrapped(request: httpx.Request) -> httpx.Response:
            shim.requests.append(request)
            return shim.handler(request)

        return httpx.AsyncClient(transport=httpx.MockTransport(wrapped), **kwargs)


def use(handler) -> _Shim:
    shim = _Shim(handler)
    llm_client.httpx = shim  # type: ignore[assignment]
    return shim


async def collect(provider, model, system, user, params):
    out = []
    async for kind, text, stats in llm_client.stream_chat(
        provider=provider, model_id=model, system=system, user=user, params=params
    ):
        out.append((kind, text, stats))
    return out


def sse(chunks: list[dict]) -> str:
    return "".join(f"data: {json.dumps(c, ensure_ascii=False)}\n\n" for c in chunks)


def run() -> None:
    # ---------------------------------------------------------------- URL 归一化
    verify(
        llm_client.normalize_base_url("http://192.168.2.252:3000") == "http://192.168.2.252:3000/v1",
        "openai 自动补 /v1",
    )
    verify(
        llm_client.normalize_base_url("http://x/v1") == "http://x/v1",
        "openai 已带 /v1 原样",
    )
    verify(
        llm_client.normalize_base_url("https://generativelanguage.googleapis.com", "gemini")
        == "https://generativelanguage.googleapis.com/v1beta",
        "gemini 自动补 /v1beta",
    )
    verify(
        llm_client.normalize_base_url("https://x/v1beta", "gemini") == "https://x/v1beta",
        "gemini 已带 /v1beta 原样",
    )
    verify(
        llm_client.normalize_base_url("https://x/v1", "gemini") == "https://x/v1",
        "gemini /v1 原样",
    )
    verify(
        llm_client.normalize_base_url(
            "https://x/v1beta/models/gemini-2.5-pro:streamGenerateContent", "gemini"
        )
        == "https://x/v1beta/models/gemini-2.5-pro:streamGenerateContent",
        "gemini 完整端点原样",
    )

    # ---------------------------------------------------------------- 鉴权头
    gemini_provider = {
        "name": "gemini",
        "protocol": "gemini",
        "base_url": "https://generativelanguage.googleapis.com",
        "api_key": "AIzaTESTKEY",
        "timeout_sec": 60,
    }
    headers = llm_client._headers(gemini_provider)
    verify(headers.get("x-goog-api-key") == "AIzaTESTKEY", "gemini 用 x-goog-api-key")
    verify("Authorization" not in headers, "gemini 不发 Bearer")
    verify(
        llm_client._headers({"protocol": "openai_compatible", "api_key": "sk-1"}).get("Authorization")
        == "Bearer sk-1",
        "openai 用 Bearer",
    )
    verify(
        llm_client._headers({"protocol": "anthropic_compatible", "api_key": "k"}).get("x-api-key") == "k",
        "anthropic 用 x-api-key",
    )

    # ---------------------------------------------------------------- gemini 流式
    chunks = [
        {"candidates": [{"content": {"parts": [{"text": "先想一下", "thought": True}]}}]},
        {"candidates": [{"content": {"parts": [{"text": "<body>你好</body>"}]}}]},
        {
            "candidates": [{"content": {"parts": [{"text": "！"}]}}],
            "usageMetadata": {"promptTokenCount": 120, "candidatesTokenCount": 34, "totalTokenCount": 154},
        },
    ]
    shim = use(lambda request: httpx.Response(200, text=sse(chunks)))
    events = asyncio.run(
        collect(gemini_provider, "gemini-2.5-pro", "系统指令", "用户原话", {"temperature": 0.3, "max_tokens": 2048, "unknown_param": 1})
    )
    req = shim.requests[0]
    verify(
        str(req.url).endswith("/v1beta/models/gemini-2.5-pro:streamGenerateContent?alt=sse"),
        f"gemini 流式端点正确：{req.url}",
    )
    body = json.loads(req.content)
    verify(body["systemInstruction"]["parts"][0]["text"] == "系统指令", "systemInstruction 正确")
    verify(body["contents"][0]["parts"][0]["text"] == "用户原话", "contents 正确")
    verify(
        body["generationConfig"]["temperature"] == 0.3
        and body["generationConfig"]["maxOutputTokens"] == 2048,
        "generationConfig 映射正确",
    )
    verify("unknown_param" not in json.dumps(body), "未知参数被忽略")
    reasoning = "".join(t for k, t, _ in events if k == "reasoning")
    content = "".join(t for k, t, _ in events if k == "content")
    stats = [s for _, _, s in events if s is not None][-1]
    verify(reasoning == "先想一下", "gemini thought 归入思考过程")
    verify(content == "<body>你好</body>！", "gemini 正文拼接正确")
    verify(
        stats.prompt_tokens == 120 and stats.completion_tokens == 34,
        "gemini usageMetadata 映射正确",
    )

    # ---------------------------------------------------------------- gemini 非流式
    payload = {
        "candidates": [
            {"content": {"parts": [{"text": "思考", "thought": True}, {"text": "正文"}]}}
        ],
        "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5},
    }
    shim = use(lambda request: httpx.Response(200, json=payload))
    events = asyncio.run(
        collect(gemini_provider, "models/gemini-2.5-flash", "s", "u", {"stream": False})
    )
    req = shim.requests[0]
    verify(
        str(req.url).endswith("/v1beta/models/gemini-2.5-flash:generateContent"),
        f"gemini 非流式端点正确：{req.url}",
    )
    verify(events[0][1] == "正文", "gemini 非流式不含思考过程")

    # ---------------------------------------------------------------- gemini 模型列表
    models_payload = {
        "models": [
            {
                "name": "models/gemini-2.5-pro",
                "supportedGenerationMethods": ["generateContent", "countTokens"],
            },
            {"name": "models/text-embedding-004", "supportedGenerationMethods": ["embedContent"]},
        ]
    }
    use(lambda request: httpx.Response(200, json=models_payload))
    models = asyncio.run(llm_client.fetch_models(gemini_provider))
    verify(
        [m["model_id"] for m in models] == ["gemini-2.5-pro"],
        "gemini 模型列表去掉 models/ 前缀并过滤非对话模型",
    )

    # ---------------------------------------------------------------- gemini 无 Key
    error_body = {"error": {"code": 403, "message": "API key not valid. Please pass a valid API key."}}
    use(lambda request: httpx.Response(403, json=error_body))
    result = asyncio.run(llm_client.test_connection({**gemini_provider, "api_key": ""}))
    verify(result.ok is False and result.status == 403, "无 Key 时连通测试失败")
    verify("Gemini" in result.hint and "API key not valid" in result.hint, f"诊断包含上游信息：{result.hint}")

    # ---------------------------------------------------------------- gemini 流内错误
    use(
        lambda request: httpx.Response(
            200, text=sse([{"error": {"code": 400, "message": "API key not valid."}}])
        )
    )
    try:
        asyncio.run(collect(gemini_provider, "gemini-2.5-pro", "s", "u", {}))
        verify(False, "流内错误应抛出")
    except llm_client.LLMError as exc:
        verify("API key not valid" in exc.message, f"流内错误被识别：{exc.message}")

    # ---------------------------------------------------------------- openai 回归
    openai_provider = {
        "name": "o",
        "protocol": "openai_compatible",
        "base_url": "http://x:3000",
        "api_key": "sk-1",
        "timeout_sec": 60,
    }
    oa_chunks = [
        {"choices": [{"delta": {"reasoning_content": "想"}}]},
        {"choices": [{"delta": {"content": "答"}}]},
        {"choices": [{"delta": {}}], "usage": {"prompt_tokens": 7, "completion_tokens": 3}},
    ]
    shim = use(lambda request: httpx.Response(200, text=sse(oa_chunks) + "data: [DONE]\n\n"))
    events = asyncio.run(collect(openai_provider, "gpt-4o-mini", "s", "u", {"temperature": 0.2}))
    verify(str(shim.requests[0].url).endswith("/v1/chat/completions"), "openai 端点不变")
    verify("".join(t for k, t, _ in events if k == "reasoning") == "想", "openai reasoning_content 仍归思考")
    verify("".join(t for k, t, _ in events if k == "content") == "答", "openai 正文正确")
    stats = [s for _, _, s in events if s is not None][-1]
    verify(stats.prompt_tokens == 7 and stats.completion_tokens == 3, "openai usage 正确")

    # ---------------------------------------------------------------- anthropic 回归
    an_provider = {
        "name": "a",
        "protocol": "anthropic_compatible",
        "base_url": "http://x",
        "api_key": "k",
        "timeout_sec": 60,
    }
    an_chunks = [
        {"type": "content_block_delta", "delta": {"type": "thinking_delta", "thinking": "想"}},
        {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "答"}},
        {"type": "message_delta", "usage": {"input_tokens": 5, "output_tokens": 2}},
    ]
    shim = use(lambda request: httpx.Response(200, text=sse(an_chunks)))
    events = asyncio.run(collect(an_provider, "claude", "s", "u", {"max_tokens": 100}))
    verify(str(shim.requests[0].url).endswith("/v1/messages"), "anthropic 端点不变")
    verify("".join(t for k, t, _ in events if k == "reasoning") == "想", "anthropic thinking 仍归思考")
    verify("".join(t for k, t, _ in events if k == "content") == "答", "anthropic 正文正确")

    # ---------------------------------------------------------------- 内网/本地端点判定
    for url in [
        "http://localhost:8000/v1",
        "http://127.0.0.1:11434",
        "http://host.docker.internal:7863/v1",
        "http://192.168.2.252:7863",
        "http://10.0.0.1:8080/v1",
        "http://172.16.5.2:3000/v1",
        "http://mybox.local:8000",
    ]:
        verify(llm_client.is_local_or_private_endpoint(url), f"local/private endpoint recognized: {url}")
    for url in [
        "https://api.openai.com/v1",
        "https://generativelanguage.googleapis.com",
        "https://api.anthropic.com",
        "http://172.32.0.1:8080",
        "",
    ]:
        verify(not llm_client.is_local_or_private_endpoint(url), f"public/invalid endpoint not local: {url}")


if __name__ == "__main__":
    run()
    print(f"多协议客户端检查：{PASSED} 通过，{len(FAILED)} 失败")
    if FAILED:
        sys.exit(1)
