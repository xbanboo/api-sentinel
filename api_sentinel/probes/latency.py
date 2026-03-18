"""Latency Fingerprint Probe — measures TTFT and generation speed."""

import statistics
from . import BaseProbe, ProbeResult, Verdict, TokenUsage
from ..detectors.baselines import find_baseline, ALL_MODELS

LIMITATIONS = [
    "中转站可以人为添加延迟来伪装成更大的模型",
    "网络延迟、服务器负载等因素会影响测量结果",
    "同一模型在不同供应商的基础设施上速度差异可能很大",
    "流式和非流式响应的延迟特征不同",
    "仅当速度差异非常显著时（如 Opus vs Haiku）才有参考价值",
]


class LatencyProbe(BaseProbe):
    name = "latency"
    icon = "⏱️"

    STANDARD_PROMPT = (
        "Write a brief paragraph about the history of the internet. "
        "Keep it to around 100 words."
    )

    def run(self, client, model: str, rounds: int = 3, **kwargs) -> ProbeResult:
        details = []
        baseline = find_baseline(model)
        tokens = TokenUsage()

        ttfts = []
        tps_list = []
        total_times = []

        messages = [{"role": "user", "content": self.STANDARD_PROMPT}]

        for i in range(rounds):
            resp = client.chat(model=model, messages=messages, max_tokens=300, stream=True)
            if resp.ok and resp.ttft_seconds > 0:
                ttfts.append(resp.ttft_seconds)
                if resp.tokens_per_second > 0:
                    tps_list.append(resp.tokens_per_second)
                total_times.append(resp.total_seconds)
                tokens.add(resp.usage)
            else:
                resp = client.chat(model=model, messages=messages, max_tokens=300, stream=False)
                if resp.ok:
                    total_times.append(resp.total_seconds)
                    if resp.tokens_per_second > 0:
                        tps_list.append(resp.tokens_per_second)
                    tokens.add(resp.usage)
                else:
                    details.append(f"  第 {i+1} 轮请求失败: {resp.error}")

        if not total_times:
            return ProbeResult(
                probe_name=self.name, verdict=Verdict.ERROR,
                summary="所有延迟测试请求均失败", details=details,
                limitations=LIMITATIONS, tokens=tokens,
            )

        avg_total = statistics.mean(total_times)
        avg_ttft = statistics.mean(ttfts) if ttfts else 0
        avg_tps = statistics.mean(tps_list) if tps_list else 0

        details.append(f"  测试轮数: {rounds}")
        details.append(f"  平均总延迟: {avg_total:.2f}s")
        if avg_ttft > 0:
            details.append(f"  平均 TTFT: {avg_ttft:.2f}s")
        if avg_tps > 0:
            details.append(f"  平均生成速度: {avg_tps:.1f} tokens/s")

        verdict = Verdict.PASS
        confidence = 0.5
        suspected = ""
        anomalies = []

        if baseline and baseline.ttft_range != (0.0, 0.0):
            ttft_lo, ttft_hi = baseline.ttft_range
            tps_lo, tps_hi = baseline.tps_range

            if avg_ttft > 0:
                details.append(f"  声称模型 TTFT 范围: {ttft_lo}-{ttft_hi}s")
                if avg_ttft < ttft_lo * 0.5:
                    anomalies.append(f"TTFT ({avg_ttft:.2f}s) 远低于预期 ({ttft_lo}-{ttft_hi}s)，可能是更小的模型")
                elif avg_ttft > ttft_hi * 2:
                    anomalies.append(f"TTFT ({avg_ttft:.2f}s) 远高于预期，可能是更大的模型或网络问题")

            if avg_tps > 0 and tps_hi > 0:
                details.append(f"  声称模型速度范围: {tps_lo}-{tps_hi} tok/s")
                if avg_tps > tps_hi * 1.5:
                    anomalies.append(f"生成速度 ({avg_tps:.0f} tok/s) 远高于预期 ({tps_lo}-{tps_hi})，可能是更小的模型")
                elif avg_tps < tps_lo * 0.5:
                    anomalies.append(f"生成速度 ({avg_tps:.0f} tok/s) 远低于预期，可能是更大的模型或负载高")

        if anomalies:
            best_match = None
            best_score = float("inf")

            for m in ALL_MODELS:
                if m.tps_range == (0.0, 0.0):
                    continue
                score = 0
                count = 0
                if avg_ttft > 0 and m.ttft_range != (0.0, 0.0):
                    ttft_mid = (m.ttft_range[0] + m.ttft_range[1]) / 2
                    score += abs(avg_ttft - ttft_mid) / max(ttft_mid, 0.01)
                    count += 1
                if avg_tps > 0 and m.tps_range != (0.0, 0.0):
                    tps_mid = (m.tps_range[0] + m.tps_range[1]) / 2
                    score += abs(avg_tps - tps_mid) / max(tps_mid, 0.01)
                    count += 1
                if count > 0:
                    score /= count
                    if score < best_score:
                        best_score = score
                        best_match = m

            if best_match and baseline and best_match.name != baseline.name:
                suspected = best_match.name
                details.append(f"  延迟特征最接近: {best_match.name}")

            verdict = Verdict.WARN if len(anomalies) == 1 else Verdict.FAIL
            confidence = min(0.8, 0.4 + len(anomalies) * 0.2)
            for a in anomalies:
                details.append(f"  ⚠️ {a}")

        summary = (
            f"延迟指纹{'发现异常' if anomalies else '正常'}"
            f" (TTFT: {avg_ttft:.2f}s, {avg_tps:.0f} tok/s)"
        )

        return ProbeResult(
            probe_name=self.name, verdict=verdict, confidence=confidence,
            summary=summary, details=details, suspected_model=suspected,
            limitations=LIMITATIONS, tokens=tokens,
            raw_data={"ttfts": ttfts, "tps_list": tps_list, "total_times": total_times}
        )
