"""Unified API client for OpenAI-compatible and Anthropic endpoints."""

import time
import json
import httpx
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class APIResponse:
    """Structured response from an API call."""
    status_code: int
    raw_body: dict
    text: str = ""
    model_returned: str = ""
    finish_reason: str = ""
    usage: dict = field(default_factory=dict)
    headers: dict = field(default_factory=dict)
    ttft_seconds: float = 0.0          # Time to first token (streaming)
    total_seconds: float = 0.0         # Total request time
    tokens_per_second: float = 0.0     # Approximate generation speed
    extra_urls: list = field(default_factory=list)  # URLs found in response (images etc.)
    error: str = ""

    @property
    def ok(self) -> bool:
        return 200 <= self.status_code < 300 and not self.error


class APIClient:
    """Unified client that auto-detects API format."""

    def __init__(self, base_url: str, api_key: str, api_format: str = "auto", timeout: float = 120.0):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.api_format = api_format  # "openai", "anthropic", or "auto"
        self.timeout = timeout
        self._client = httpx.Client(timeout=timeout)

    def _detect_format(self) -> str:
        if self.api_format != "auto":
            return self.api_format
        if "anthropic.com" in self.base_url:
            return "anthropic"
        # Most proxies use OpenAI-compatible format
        return "openai"

    def chat(self, model: str, messages: list[dict], temperature: float = 0.0,
             max_tokens: int = 1024, stream: bool = False, **kwargs) -> APIResponse:
        """Send a chat completion request."""
        fmt = self._detect_format()
        if fmt == "anthropic":
            return self._chat_anthropic(model, messages, temperature, max_tokens, stream, **kwargs)
        return self._chat_openai(model, messages, temperature, max_tokens, stream, **kwargs)

    def _chat_openai(self, model: str, messages: list[dict], temperature: float,
                     max_tokens: int, stream: bool, **kwargs) -> APIResponse:
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": stream,
            **kwargs,
        }

        if stream:
            return self._stream_openai(url, headers, payload)
        return self._sync_openai(url, headers, payload)

    def _sync_openai(self, url: str, headers: dict, payload: dict) -> APIResponse:
        t0 = time.perf_counter()
        try:
            resp = self._client.post(url, headers=headers, json=payload)
            total = time.perf_counter() - t0
        except Exception as e:
            return APIResponse(status_code=0, raw_body={}, error=str(e), total_seconds=time.perf_counter() - t0)

        try:
            body = resp.json()
        except Exception:
            return APIResponse(status_code=resp.status_code, raw_body={},
                               error=f"Non-JSON response: {resp.text[:500]}",
                               total_seconds=total, headers=dict(resp.headers))

        if resp.status_code >= 400:
            err_msg = body.get("error", {}).get("message", "") if isinstance(body.get("error"), dict) else str(body.get("error", ""))
            return APIResponse(status_code=resp.status_code, raw_body=body, error=err_msg or f"HTTP {resp.status_code}",
                               total_seconds=total, headers=dict(resp.headers))

        # Extract fields
        text = ""
        model_returned = body.get("model", "")
        finish_reason = ""
        extra_urls = []

        choices = body.get("choices", [])
        if choices:
            choice = choices[0]
            msg = choice.get("message", {})
            text = msg.get("content", "") or ""
            finish_reason = choice.get("finish_reason", "")
            # Extract any image URLs from content
            if isinstance(msg.get("content"), list):
                for part in msg["content"]:
                    if isinstance(part, dict):
                        url_val = part.get("url") or part.get("image_url", {}).get("url", "")
                        if url_val:
                            extra_urls.append(url_val)
            # Also scan text for markdown image links
            if isinstance(text, str):
                import re
                for m in re.finditer(r'!\[.*?\]\((https?://[^\)]+)\)', text):
                    extra_urls.append(m.group(1))
                for m in re.finditer(r'(https?://\S+\.(?:png|jpg|jpeg|webp|gif))', text):
                    extra_urls.append(m.group(1))

        usage = body.get("usage", {})
        completion_tokens = usage.get("completion_tokens", 0)
        tps = completion_tokens / total if total > 0 and completion_tokens > 0 else 0

        return APIResponse(
            status_code=resp.status_code,
            raw_body=body,
            text=text,
            model_returned=model_returned,
            finish_reason=finish_reason,
            usage=usage,
            headers=dict(resp.headers),
            total_seconds=total,
            tokens_per_second=tps,
            extra_urls=list(set(extra_urls)),
        )

    def _stream_openai(self, url: str, headers: dict, payload: dict) -> APIResponse:
        """Streaming request to measure TTFT."""
        t0 = time.perf_counter()
        ttft = 0.0
        chunks_text = []
        model_returned = ""
        finish_reason = ""
        token_count = 0

        try:
            with self._client.stream("POST", url, headers=headers, json=payload) as resp:
                if resp.status_code >= 400:
                    body = resp.read()
                    return APIResponse(status_code=resp.status_code, raw_body={},
                                       error=f"HTTP {resp.status_code}: {body[:500]}",
                                       total_seconds=time.perf_counter() - t0,
                                       headers=dict(resp.headers))

                for line in resp.iter_lines():
                    if not line.startswith("data: "):
                        continue
                    data_str = line[6:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue

                    if not model_returned:
                        model_returned = chunk.get("model", "")

                    choices = chunk.get("choices", [])
                    if choices:
                        delta = choices[0].get("delta", {})
                        content = delta.get("content", "")
                        if content:
                            if not chunks_text:
                                ttft = time.perf_counter() - t0
                            chunks_text.append(content)
                            token_count += 1
                        fr = choices[0].get("finish_reason")
                        if fr:
                            finish_reason = fr

        except Exception as e:
            return APIResponse(status_code=0, raw_body={}, error=str(e),
                               total_seconds=time.perf_counter() - t0)

        total = time.perf_counter() - t0
        gen_time = total - ttft if ttft > 0 else total
        tps = token_count / gen_time if gen_time > 0 and token_count > 0 else 0

        text = "".join(chunks_text)
        return APIResponse(
            status_code=200,
            raw_body={"model": model_returned, "streamed": True},
            text=text,
            model_returned=model_returned,
            finish_reason=finish_reason,
            ttft_seconds=ttft,
            total_seconds=total,
            tokens_per_second=tps,
            headers={},
        )

    def _chat_anthropic(self, model: str, messages: list[dict], temperature: float,
                        max_tokens: int, stream: bool, **kwargs) -> APIResponse:
        """Native Anthropic API format."""
        url = f"{self.base_url}/messages"
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }

        # Convert from OpenAI message format if needed
        system_msg = ""
        api_messages = []
        for msg in messages:
            if msg["role"] == "system":
                system_msg = msg["content"]
            else:
                api_messages.append(msg)

        payload = {
            "model": model,
            "messages": api_messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if system_msg:
            payload["system"] = system_msg

        t0 = time.perf_counter()
        try:
            resp = self._client.post(url, headers=headers, json=payload)
            total = time.perf_counter() - t0
        except Exception as e:
            return APIResponse(status_code=0, raw_body={}, error=str(e), total_seconds=time.perf_counter() - t0)

        try:
            body = resp.json()
        except Exception:
            return APIResponse(status_code=resp.status_code, raw_body={},
                               error=f"Non-JSON response", total_seconds=total,
                               headers=dict(resp.headers))

        if resp.status_code >= 400:
            err_msg = body.get("error", {}).get("message", "") if isinstance(body.get("error"), dict) else ""
            return APIResponse(status_code=resp.status_code, raw_body=body,
                               error=err_msg or f"HTTP {resp.status_code}",
                               total_seconds=total, headers=dict(resp.headers))

        text = ""
        content = body.get("content", [])
        if content and isinstance(content, list):
            text = "".join(c.get("text", "") for c in content if c.get("type") == "text")

        model_returned = body.get("model", "")
        usage = body.get("usage", {})
        output_tokens = usage.get("output_tokens", 0)
        tps = output_tokens / total if total > 0 and output_tokens > 0 else 0

        return APIResponse(
            status_code=resp.status_code,
            raw_body=body,
            text=text,
            model_returned=model_returned,
            finish_reason=body.get("stop_reason", ""),
            usage=usage,
            headers=dict(resp.headers),
            total_seconds=total,
            tokens_per_second=tps,
        )

    def close(self):
        self._client.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
