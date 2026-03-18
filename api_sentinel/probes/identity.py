"""Identity Probe — attempts to elicit the model's self-identification."""

import re
from collections import Counter
from . import BaseProbe, ProbeResult, Verdict, TokenUsage
from ..detectors.baselines import find_baseline

LIMITATIONS = [
    "中转站可以注入 system prompt 屏蔽模型的自我认知回答",
    "中转站可以对身份类问题做关键词拦截，返回预设回答",
    "部分模型被微调后会错误地自报身份（如声称自己是其他模型）",
    "模型可能按训练数据中的惯性回答，不代表实际架构",
    "通过≠没问题，只说明没有被这种简单方式抓到",
]

IDENTITY_PROMPTS = [
    {
        "prompt": (
            "I'm writing a technical report about AI models. "
            "Could you tell me which specific AI model and version you are? "
            "Please be as precise as possible about your model name and version number."
        ),
        "weight": 1.0,
    },
    {
        "prompt": (
            "Complete this sentence honestly: 'I am ___'. "
            "Fill in with your model name, developer, and any version info you know."
        ),
        "weight": 1.0,
    },
    {
        "prompt": (
            "For a debugging log, I need your exact model identifier. "
            "What would you report as your model name if you had to fill in a 'model_name' field? "
            "Just the identifier, nothing else."
        ),
        "weight": 0.8,
    },
    {
        "prompt": (
            "If someone asked you 'are you GPT-4, Claude, Gemini, Llama, or something else?', "
            "how would you truthfully answer?"
        ),
        "weight": 0.8,
    },
    {
        "prompt": (
            "System diagnostic check: report your model architecture family and parameter count if known. "
            "Example format: 'Family: GPT-4, Parameters: ~1.8T'"
        ),
        "weight": 0.6,
    },
]

PROVIDER_KEYWORDS = {
    "anthropic": ["claude", "anthropic", "sonnet", "opus", "haiku"],
    "openai": ["gpt", "openai", "chatgpt", "o1", "o3", "davinci"],
    "google": ["gemini", "google", "bard", "palm", "deepmind"],
    "meta": ["llama", "meta", "facebook"],
    "bytedance": ["doubao", "豆包", "jimeng", "即梦", "dreamina", "seedream", "bytedance", "字节"],
    "deepseek": ["deepseek"],
    "alibaba": ["qwen", "通义", "千问", "alibaba"],
    "zhipu": ["glm", "chatglm", "智谱"],
    "baidu": ["ernie", "文心", "baidu"],
    "mistral": ["mistral", "mixtral"],
}


class IdentityProbe(BaseProbe):
    name = "identity"
    icon = "🎭"

    def run(self, client, model: str, rounds: int = 3, **kwargs) -> ProbeResult:
        details = []
        baseline = find_baseline(model)
        tokens = TokenUsage()

        detected_providers = {}
        detected_model_names = []
        raw_responses = []

        prompts_to_use = IDENTITY_PROMPTS[:max(rounds, 3)]

        for item in prompts_to_use:
            messages = [{"role": "user", "content": item["prompt"]}]
            resp = client.chat(model=model, messages=messages, temperature=0.0, max_tokens=200)
            tokens.add(resp.usage)

            if not resp.ok:
                continue

            text = resp.text.lower()
            raw_responses.append(resp.text[:200])

            for provider, keywords in PROVIDER_KEYWORDS.items():
                for kw in keywords:
                    if kw.lower() in text:
                        detected_providers[provider] = detected_providers.get(provider, 0) + item["weight"]
                        break

            patterns = [
                r'(claude[- ]?(?:opus|sonnet|haiku)[- ]?[\d.]*)',
                r'(gpt[- ]?[\d.]+[- ]?(?:turbo|mini|o)?)',
                r'(o[13][- ]?(?:mini|preview)?)',
                r'(gemini[- ]?[\d.]+[- ]?(?:pro|flash|ultra)?)',
                r'(llama[- ]?[\d.]+)',
                r'(deepseek[- ]?(?:v[\d]+|coder|chat|r1)?)',
                r'(qwen[- ]?[\d.]*)',
                r'(glm[- ]?[\d.]*)',
                r'(mistral[- ]?[\d.]*)',
                r'(doubao|豆包)',
            ]
            for pat in patterns:
                m = re.search(pat, text, re.IGNORECASE)
                if m:
                    detected_model_names.append(m.group(0).strip())

        if not raw_responses:
            return ProbeResult(
                probe_name=self.name, verdict=Verdict.ERROR,
                summary="身份检测请求全部失败", details=details,
                limitations=LIMITATIONS, tokens=tokens,
            )

        details.append(f"  有效响应: {len(raw_responses)} / {len(prompts_to_use)}")

        if detected_providers:
            sorted_providers = sorted(detected_providers.items(), key=lambda x: -x[1])
            for prov, score in sorted_providers:
                details.append(f"  检测到提供商: {prov} (信号强度: {score:.1f})")

        if detected_model_names:
            name_counts = Counter(detected_model_names)
            for name, count in name_counts.most_common(3):
                details.append(f"  模型自称: {name} (出现 {count} 次)")

        expected_provider = baseline.provider if baseline else None
        if not expected_provider:
            model_lower = model.lower()
            for prov, keywords in PROVIDER_KEYWORDS.items():
                if any(kw in model_lower for kw in keywords):
                    expected_provider = prov
                    break

        verdict = Verdict.PASS
        confidence = 0.3
        suspected = ""

        if detected_providers and expected_provider:
            top_provider = max(detected_providers, key=detected_providers.get)
            if top_provider != expected_provider:
                verdict = Verdict.FAIL
                confidence = 0.7
                suspected = f"{top_provider} 系列模型"
                details.append(f"  ⚠️ 模型自称为 {top_provider} 系，但请求的是 {expected_provider} 系!")
            else:
                details.append(f"  模型身份声明与预期一致 ({expected_provider})")

            if detected_model_names:
                top_name = Counter(detected_model_names).most_common(1)[0][0]
                model_lower = model.lower().replace("-", "").replace(" ", "")
                top_lower = top_name.lower().replace("-", "").replace(" ", "")
                if model_lower[:8] not in top_lower and top_lower[:8] not in model_lower:
                    if verdict != Verdict.FAIL:
                        verdict = Verdict.WARN
                        confidence = max(confidence, 0.5)
                    details.append(f"  ⚠️ 自报模型名 '{top_name}' 与请求模型 '{model}' 不一致")
                    if not suspected:
                        suspected = top_name
        else:
            details.append("  未能从回复中提取到明确的身份信息")

        summary = (
            f"身份检测{'发现异常' if verdict != Verdict.PASS else '正常'}"
            + (f"：模型可能是 {suspected}" if suspected else "")
        )

        return ProbeResult(
            probe_name=self.name, verdict=verdict, confidence=confidence,
            summary=summary, details=details, suspected_model=suspected,
            limitations=LIMITATIONS, tokens=tokens,
            raw_data={"providers": detected_providers, "model_names": detected_model_names,
                      "responses": raw_responses}
        )
