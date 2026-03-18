"""Stylometry Probe — analyzes output patterns and writing characteristics."""

import re
import statistics
from . import BaseProbe, ProbeResult, Verdict, TokenUsage
from ..detectors.baselines import find_baseline

LIMITATIONS = [
    "输出风格受 system prompt、temperature、max_tokens 等参数影响很大",
    "中转站可以在转发前注入 system prompt 来改变输出风格",
    "同一模型不同版本的风格可能有显著差异",
    "样本量较小（3条），统计结论可信度有限",
    "该探针更适合作为辅助参考，不宜作为单独判断依据",
]


class StylometryProbe(BaseProbe):
    name = "stylometry"
    icon = "📊"

    PROMPTS = [
        "Explain what machine learning is in simple terms.",
        "What are the pros and cons of remote work?",
        "Describe how a car engine works.",
    ]

    def run(self, client, model: str, rounds: int = 3, **kwargs) -> ProbeResult:
        details = []
        baseline = find_baseline(model)
        tokens = TokenUsage()

        lengths = []
        word_counts = []
        sentence_counts = []
        uses_markdown = 0
        uses_emoji = 0
        uses_bullet = 0

        for prompt in self.PROMPTS[:rounds]:
            messages = [{"role": "user", "content": prompt}]
            resp = client.chat(model=model, messages=messages, temperature=0.3, max_tokens=600)
            tokens.add(resp.usage)

            if not resp.ok:
                details.append(f"  请求失败: {resp.error}")
                continue

            text = resp.text
            if not text:
                continue

            lengths.append(len(text))
            words = text.split()
            word_counts.append(len(words))
            sentences = re.split(r'[.!?。！？]+', text)
            sentence_counts.append(len([s for s in sentences if s.strip()]))

            if re.search(r'#{1,3}\s|^\*\s|\*\*', text, re.MULTILINE):
                uses_markdown += 1
            if re.search(r'[\U0001f300-\U0001f9ff]', text):
                uses_emoji += 1
            if re.search(r'^[\s]*[-•*]\s', text, re.MULTILINE):
                uses_bullet += 1

        if not lengths:
            return ProbeResult(
                probe_name=self.name, verdict=Verdict.ERROR,
                summary="所有风格测试请求均失败", details=details,
                limitations=LIMITATIONS, tokens=tokens,
            )

        n = len(lengths)
        avg_len = statistics.mean(lengths)
        avg_words = statistics.mean(word_counts)
        avg_sentences = statistics.mean(sentence_counts)
        avg_words_per_sentence = avg_words / max(avg_sentences, 1)

        details.append(f"  样本数: {n}")
        details.append(f"  平均回复长度: {avg_len:.0f} 字符 / {avg_words:.0f} 词")
        details.append(f"  平均句子数: {avg_sentences:.1f}")
        details.append(f"  平均句长: {avg_words_per_sentence:.1f} 词/句")
        details.append(f"  使用 Markdown: {uses_markdown}/{n}")
        details.append(f"  使用列表/要点: {uses_bullet}/{n}")
        details.append(f"  使用 Emoji: {uses_emoji}/{n}")

        if avg_words < 60:
            length_class = "short"
        elif avg_words < 150:
            length_class = "medium"
        elif avg_words < 300:
            length_class = "long"
        else:
            length_class = "very_long"

        details.append(f"  回复长度分类: {length_class}")

        verdict = Verdict.PASS
        confidence = 0.4
        suspected = ""
        anomalies = []

        if baseline:
            expected_length = baseline.avg_response_length
            length_order = {"short": 0, "medium": 1, "long": 2, "very_long": 3}
            length_diff = length_order.get(length_class, 1) - length_order.get(expected_length, 1)

            if abs(length_diff) >= 2:
                anomalies.append(
                    f"回复长度 ({length_class}) 与声称模型预期 ({expected_length}) 差异显著"
                )
            elif abs(length_diff) == 1:
                details.append(f"  回复长度略有偏差 (实际: {length_class}, 预期: {expected_length})")

            if baseline.verbose and uses_bullet == 0 and avg_words < 80:
                anomalies.append("旗舰模型通常更详细，但当前回复异常简短")

        if anomalies:
            verdict = Verdict.WARN
            confidence = 0.5
            for a in anomalies:
                details.append(f"  ⚠️ {a}")
            summary = "输出风格与声称模型有偏差"
        else:
            summary = "输出风格特征正常"

        return ProbeResult(
            probe_name=self.name, verdict=verdict, confidence=confidence,
            summary=summary, details=details, suspected_model=suspected,
            limitations=LIMITATIONS, tokens=tokens,
            raw_data={
                "avg_length": avg_len, "avg_words": avg_words,
                "length_class": length_class,
                "markdown_ratio": uses_markdown / max(n, 1),
                "bullet_ratio": uses_bullet / max(n, 1),
            }
        )
