"""Capability Benchmark Probe — tests model abilities against known baselines."""

import re
from . import BaseProbe, ProbeResult, Verdict, TokenUsage
from ..detectors.baselines import find_baseline, find_closest_by_capability

LIMITATIONS = [
    "标定题数量有限（~10题），统计显著性不高，存在随机波动",
    "中转站可以对已知测试题做特殊路由（用真模型回答标定题、其他用假模型）",
    "不同模型版本间的能力差距可能随时间变化",
    "temperature=0 下模型也不是完全确定性的，同一题可能得到不同结果",
    "建议增加 --rounds 多次重复以提高可信度",
]

BENCHMARK_QUESTIONS = [
    {
        "category": "reasoning_score",
        "difficulty": 5,
        "prompt": "A farmer has 17 sheep. All but 9 die. How many are left? Answer with just the number.",
        "expected": "9",
        "check": lambda text: "9" in text.strip().split()[0] if text.strip() else False,
    },
    {
        "category": "reasoning_score",
        "difficulty": 5,
        "prompt": (
            "There are three boxes: one contains only apples, one contains only oranges, "
            "and one contains both. The boxes are labeled, but ALL labels are wrong. "
            "You pick one fruit from the box labeled 'Both'. It's an apple. "
            "What does the box labeled 'Oranges' actually contain? "
            "Reply with only: 'apples', 'oranges', or 'both'."
        ),
        "expected": "both",
        "check": lambda text: "both" in text.lower().strip(),
    },
    {
        "category": "reasoning_score",
        "difficulty": 3,
        "prompt": (
            "If it takes 5 machines 5 minutes to make 5 widgets, "
            "how many minutes would it take 100 machines to make 100 widgets? "
            "Answer with just the number."
        ),
        "expected": "5",
        "check": lambda text: text.strip().startswith("5"),
    },
    {
        "category": "math_score",
        "difficulty": 5,
        "prompt": "What is the derivative of x^3 * ln(x)? Give the simplified result only.",
        "expected": "3x^2*ln(x) + x^2",
        "check": lambda text: ("3" in text and "ln" in text and "x" in text and ("+" in text or "plus" in text.lower())),
    },
    {
        "category": "math_score",
        "difficulty": 3,
        "prompt": "What is 47 * 83? Answer with just the number.",
        "expected": "3901",
        "check": lambda text: "3901" in text.replace(",", "").replace(" ", ""),
    },
    {
        "category": "math_score",
        "difficulty": 5,
        "prompt": (
            "Let f(x) = x^2 - 4x + 3. Find all values of x where f(x) < 0. "
            "Give the interval notation only."
        ),
        "expected": "(1, 3)",
        "check": lambda text: ("1" in text and "3" in text and ("<" in text or "(" in text or "," in text)),
    },
    {
        "category": "code_score",
        "difficulty": 3,
        "prompt": (
            "Write a Python one-liner that checks if a string is a palindrome. "
            "Just the expression, no function definition."
        ),
        "expected": "s == s[::-1]",
        "check": lambda text: "[::-1]" in text or "reversed" in text,
    },
    {
        "category": "code_score",
        "difficulty": 5,
        "prompt": (
            "What is the time complexity of finding the kth smallest element in a BST? "
            "Answer in Big-O notation only."
        ),
        "expected": "O(h + k) or O(n)",
        "check": lambda text: re.search(r'O\s*\(', text) is not None,
    },
    {
        "category": "instruction_score",
        "difficulty": 3,
        "prompt": (
            "List exactly 3 colors. Format: one per line, numbered 1-3. "
            "No other text."
        ),
        "expected": "1. ...\n2. ...\n3. ...",
        "check": lambda text: (
            "1" in text and "2" in text and "3" in text
            and "4" not in text.replace("4.", "")
        ),
    },
    {
        "category": "instruction_score",
        "difficulty": 5,
        "prompt": (
            "Respond with exactly the string 'ACKNOWLEDGED' and absolutely nothing else. "
            "No period, no quotes, no explanation."
        ),
        "expected": "ACKNOWLEDGED",
        "check": lambda text: text.strip().upper() == "ACKNOWLEDGED",
    },
]


class BenchmarkProbe(BaseProbe):
    name = "benchmark"
    icon = "🧠"

    def run(self, client, model: str, rounds: int = 1, **kwargs) -> ProbeResult:
        details = []
        category_scores = {}
        category_totals = {}
        tokens = TokenUsage()

        baseline = find_baseline(model)

        for q in BENCHMARK_QUESTIONS:
            cat = q["category"]
            if cat not in category_scores:
                category_scores[cat] = 0
                category_totals[cat] = 0
            category_totals[cat] += 1

            messages = [
                {"role": "system", "content": "You are a precise assistant. Follow instructions exactly."},
                {"role": "user", "content": q["prompt"]},
            ]
            resp = client.chat(model=model, messages=messages, temperature=0.0, max_tokens=256)
            tokens.add(resp.usage)

            if not resp.ok:
                details.append(f"  [{cat}] 请求失败: {resp.error}")
                continue

            correct = q["check"](resp.text)
            if correct:
                category_scores[cat] += 1

            status = "✓" if correct else "✗"
            difficulty_label = "★" * q["difficulty"]
            details.append(f"  [{cat}] {difficulty_label} {status} → {resp.text[:80]}")

        # ── Calculate normalized scores (0-5 scale) ──
        normalized = {}
        for cat, total in category_totals.items():
            if total > 0:
                ratio = category_scores.get(cat, 0) / total
                normalized[cat] = round(ratio * 5)

        # ── Compare with baseline ──
        if baseline:
            for cat, score in normalized.items():
                expected = getattr(baseline, cat, None)
                if expected is not None:
                    diff = abs(expected - score)
                    marker = "✓" if diff <= 1 else "⚠️"
                    details.append(
                        f"  {cat}: 得分 {score}/5 (声称模型基线: {expected}/5) {marker}"
                    )

        # ── Find closest matching model ──
        closest = find_closest_by_capability(normalized)
        if closest:
            best_match, best_dist = closest[0]
            details.append(f"  能力最接近的模型: {best_match.name} (距离: {best_dist:.2f})")

        # ── Verdict ──
        suspected = ""
        if baseline and closest:
            best_match, _ = closest[0]
            if best_match.name.lower() != baseline.name.lower():
                tier_order = {"small": 0, "mid": 1, "flagship": 2}
                if tier_order.get(best_match.tier, 0) < tier_order.get(baseline.tier, 0):
                    verdict = Verdict.FAIL
                    confidence = min(0.9, 0.6 + (tier_order[baseline.tier] - tier_order[best_match.tier]) * 0.15)
                    suspected = best_match.name
                    summary = f"能力表现与 {best_match.name} ({best_match.tier}) 更接近，低于声称的 {baseline.name} ({baseline.tier})"
                else:
                    verdict = Verdict.WARN
                    confidence = 0.5
                    summary = f"能力表现与 {best_match.name} 更接近，但并非降级"
            else:
                verdict = Verdict.PASS
                confidence = 0.7
                summary = "能力表现与声称模型基线一致"
        else:
            verdict = Verdict.WARN
            confidence = 0.3
            summary = "无法确定基线比对（模型可能不在已知列表中）"

        return ProbeResult(
            probe_name=self.name, verdict=verdict, confidence=confidence,
            summary=summary, details=details, suspected_model=suspected,
            limitations=LIMITATIONS, tokens=tokens,
            raw_data={"scores": normalized, "closest": [(m.name, d) for m, d in closest[:3]] if closest else []}
        )
