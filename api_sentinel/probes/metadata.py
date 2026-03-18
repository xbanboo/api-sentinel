"""Metadata Fingerprint Probe — checks response model field and resource URLs."""

from . import BaseProbe, ProbeResult, Verdict, TokenUsage
from ..detectors.baselines import find_baseline, ALL_MODELS
from urllib.parse import urlparse

LIMITATIONS = [
    "中转站可以轻松伪造响应中的 model 字段，通过不代表安全",
    "仅当中转站「偷懒」未修改元数据时才能直接抓到",
    "URL 域名检测仅适用于图像生成等返回资源链接的模型",
    "部分中转站会剥离有用的响应头信息",
]


class MetadataProbe(BaseProbe):
    name = "metadata"
    icon = "🏷️"

    def run(self, client, model: str, rounds: int = 3, **kwargs) -> ProbeResult:
        details = []
        verdicts = []
        suspected = ""
        tokens = TokenUsage()

        # ── Test 1: model field mismatch ──
        messages = [{"role": "user", "content": "Say 'hello' and nothing else."}]
        resp = client.chat(model=model, messages=messages, max_tokens=50)
        tokens.add(resp.usage)

        if not resp.ok:
            return ProbeResult(
                probe_name=self.name, verdict=Verdict.ERROR,
                summary=f"API request failed: {resp.error}", details=[resp.error],
                limitations=LIMITATIONS, tokens=tokens,
            )

        returned_model = resp.model_returned.lower().strip()
        requested_model = model.lower().strip()

        if returned_model and returned_model != requested_model:
            if not returned_model.startswith(requested_model.split("-")[0]):
                details.append(f"请求模型: {model}")
                details.append(f"响应 model 字段: {resp.model_returned} ⚠️ 不匹配!")
                verdicts.append(Verdict.FAIL)
                suspected = resp.model_returned

                baseline = find_baseline(resp.model_returned)
                if baseline:
                    details.append(f"识别为: {baseline.name} ({baseline.provider})")
                    suspected = baseline.name
            else:
                details.append(f"响应 model 字段: {resp.model_returned} (版本差异，可接受)")
                verdicts.append(Verdict.PASS)
        elif returned_model:
            details.append(f"响应 model 字段: {resp.model_returned} ✓ 一致")
            verdicts.append(Verdict.PASS)
        else:
            details.append("响应中无 model 字段 ⚠️")
            verdicts.append(Verdict.WARN)

        # ── Test 2: response header analysis ──
        interesting_headers = {}
        for key, val in resp.headers.items():
            key_lower = key.lower()
            if any(kw in key_lower for kw in [
                "x-model", "x-request-id", "x-ratelimit", "server",
                "x-powered-by", "cf-ray", "via", "x-proxy"
            ]):
                interesting_headers[key] = val

        if interesting_headers:
            details.append(f"有用的响应头: {interesting_headers}")
            for key, val in interesting_headers.items():
                if "model" in key.lower() and val.lower() != requested_model:
                    details.append(f"响应头 {key}: {val} ⚠️ 暴露真实模型!")
                    verdicts.append(Verdict.FAIL)
                    if not suspected:
                        suspected = val

        # ── Test 3: resource URL domain analysis ──
        if resp.extra_urls:
            details.append(f"返回资源 URL: {len(resp.extra_urls)} 个")
            baseline = find_baseline(model)
            if baseline and baseline.known_domains:
                for url in resp.extra_urls:
                    domain = urlparse(url).netloc
                    domain_match = any(d in domain for d in baseline.known_domains)
                    if not domain_match:
                        details.append(f"URL 域名 {domain} 不属于 {baseline.provider} ⚠️")
                        for other in ALL_MODELS:
                            if any(d in domain for d in other.known_domains):
                                details.append(f"该域名属于 {other.provider} ({other.name})")
                                suspected = other.name
                                verdicts.append(Verdict.FAIL)
                                break
                        else:
                            verdicts.append(Verdict.WARN)
                    else:
                        details.append(f"URL 域名 {domain} ✓ 属于 {baseline.provider}")
                        verdicts.append(Verdict.PASS)

        # ── Aggregate ──
        if Verdict.FAIL in verdicts:
            overall = Verdict.FAIL
            confidence = 0.95
            summary = f"元数据检测发现严重异常：响应指向 {suspected or '未知模型'}"
        elif Verdict.WARN in verdicts:
            overall = Verdict.WARN
            confidence = 0.5
            summary = "元数据存在可疑之处，建议结合其他检测"
        else:
            overall = Verdict.PASS
            confidence = 0.8
            summary = "元数据检测未发现异常（注意：中转站可以轻松伪造此字段）"

        return ProbeResult(
            probe_name=self.name, verdict=overall, confidence=confidence,
            summary=summary, details=details, suspected_model=suspected,
            limitations=LIMITATIONS, tokens=tokens,
            raw_data={"model_returned": resp.model_returned, "headers": interesting_headers,
                      "urls": resp.extra_urls}
        )
