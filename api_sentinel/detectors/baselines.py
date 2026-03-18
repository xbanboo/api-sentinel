"""Known model baselines for comparison."""

from dataclasses import dataclass, field


@dataclass
class ModelBaseline:
    """Known characteristics of a model."""
    name: str
    provider: str
    tier: str                          # "flagship", "mid", "small"
    known_aliases: list[str] = field(default_factory=list)

    # Capability scores (0-5 scale)
    reasoning_score: int = 0           # Complex logical reasoning
    math_score: int = 0                # Mathematical problem solving
    code_score: int = 0                # Code generation quality
    instruction_score: int = 0         # Instruction following precision

    # Latency profile
    ttft_range: tuple[float, float] = (0.0, 0.0)   # Typical TTFT in seconds
    tps_range: tuple[float, float] = (0.0, 0.0)    # Typical tokens/second

    # Output characteristics
    avg_response_length: str = "medium"   # "short", "medium", "long", "very_long"
    verbose: bool = False

    # Identity markers
    known_domains: list[str] = field(default_factory=list)  # CDN/resource domains
    identity_hints: list[str] = field(default_factory=list)  # Self-identification patterns


# ──────────────────────────────────────────
# Anthropic Models
# ──────────────────────────────────────────

CLAUDE_OPUS_4 = ModelBaseline(
    name="claude-opus-4-20250514",
    provider="anthropic",
    tier="flagship",
    known_aliases=["claude-opus-4", "opus-4", "opus"],
    reasoning_score=5, math_score=5, code_score=5, instruction_score=5,
    ttft_range=(1.5, 4.0), tps_range=(15, 40),
    avg_response_length="very_long", verbose=True,
    identity_hints=["Claude", "Anthropic"],
)

CLAUDE_SONNET_4 = ModelBaseline(
    name="claude-sonnet-4-20250514",
    provider="anthropic",
    tier="mid",
    known_aliases=["claude-sonnet-4", "sonnet-4", "sonnet"],
    reasoning_score=4, math_score=4, code_score=4, instruction_score=4,
    ttft_range=(0.8, 2.5), tps_range=(30, 70),
    avg_response_length="long", verbose=False,
    identity_hints=["Claude", "Anthropic"],
)

CLAUDE_HAIKU_45 = ModelBaseline(
    name="claude-haiku-4-5-20251001",
    provider="anthropic",
    tier="small",
    known_aliases=["claude-haiku-4.5", "haiku-4.5", "haiku"],
    reasoning_score=2, math_score=2, code_score=3, instruction_score=3,
    ttft_range=(0.2, 0.8), tps_range=(70, 150),
    avg_response_length="short", verbose=False,
    identity_hints=["Claude", "Anthropic"],
)

# ──────────────────────────────────────────
# OpenAI Models
# ──────────────────────────────────────────

GPT_4O = ModelBaseline(
    name="gpt-4o",
    provider="openai",
    tier="flagship",
    known_aliases=["gpt-4o-2024-11-20", "chatgpt-4o-latest"],
    reasoning_score=5, math_score=4, code_score=5, instruction_score=5,
    ttft_range=(0.5, 2.0), tps_range=(40, 90),
    avg_response_length="long", verbose=True,
    identity_hints=["OpenAI", "GPT"],
)

GPT_4O_MINI = ModelBaseline(
    name="gpt-4o-mini",
    provider="openai",
    tier="small",
    known_aliases=["gpt-4o-mini-2024-07-18"],
    reasoning_score=3, math_score=2, code_score=3, instruction_score=3,
    ttft_range=(0.2, 0.8), tps_range=(70, 150),
    avg_response_length="medium", verbose=False,
    identity_hints=["OpenAI", "GPT"],
)

O1 = ModelBaseline(
    name="o1",
    provider="openai",
    tier="flagship",
    known_aliases=["o1-2024-12-17"],
    reasoning_score=5, math_score=5, code_score=5, instruction_score=4,
    ttft_range=(3.0, 30.0), tps_range=(10, 30),
    avg_response_length="long", verbose=True,
    identity_hints=["OpenAI"],
)

O3_MINI = ModelBaseline(
    name="o3-mini",
    provider="openai",
    tier="mid",
    known_aliases=["o3-mini-2025-01-31"],
    reasoning_score=4, math_score=4, code_score=4, instruction_score=4,
    ttft_range=(1.0, 10.0), tps_range=(30, 60),
    avg_response_length="medium", verbose=False,
    identity_hints=["OpenAI"],
)

GPT_35_TURBO = ModelBaseline(
    name="gpt-3.5-turbo",
    provider="openai",
    tier="small",
    known_aliases=["gpt-3.5-turbo-0125"],
    reasoning_score=2, math_score=1, code_score=2, instruction_score=2,
    ttft_range=(0.1, 0.5), tps_range=(80, 200),
    avg_response_length="short", verbose=False,
    identity_hints=["OpenAI", "GPT"],
)

# ──────────────────────────────────────────
# Google Models
# ──────────────────────────────────────────

GEMINI_25_PRO = ModelBaseline(
    name="gemini-2.5-pro",
    provider="google",
    tier="flagship",
    known_aliases=["gemini-2.5-pro-preview"],
    reasoning_score=5, math_score=5, code_score=5, instruction_score=4,
    ttft_range=(1.0, 5.0), tps_range=(20, 60),
    avg_response_length="long", verbose=True,
    identity_hints=["Google", "Gemini"],
)

GEMINI_20_FLASH = ModelBaseline(
    name="gemini-2.0-flash",
    provider="google",
    tier="mid",
    known_aliases=["gemini-2.0-flash-001"],
    reasoning_score=3, math_score=3, code_score=3, instruction_score=3,
    ttft_range=(0.3, 1.0), tps_range=(60, 120),
    avg_response_length="medium", verbose=False,
    identity_hints=["Google", "Gemini"],
)

# ──────────────────────────────────────────
# Image Generation Models (for resource URL detection)
# ──────────────────────────────────────────

DALLE3 = ModelBaseline(
    name="dall-e-3",
    provider="openai",
    tier="flagship",
    known_aliases=["dalle-3"],
    known_domains=["oaidalleapiprodscus.blob.core.windows.net", "openai.com"],
    identity_hints=["DALL-E", "OpenAI"],
)

JIMENG_50 = ModelBaseline(
    name="jimeng-5.0-4k",
    provider="bytedance",
    tier="mid",
    known_aliases=["jimeng-5.0", "seedream-5.0"],
    known_domains=["byteimg.com", "dreamina", "tos-cn-i"],
    identity_hints=["即梦", "Jimeng", "Dreamina", "ByteDance"],
)

NANO_BANANA_PRO = ModelBaseline(
    name="nanobananapro-4k",
    provider="google",
    tier="flagship",
    known_aliases=["nano-banana-pro", "gemini-3-pro-image"],
    known_domains=["googleapis.com", "google.com"],
    identity_hints=["Google", "Gemini"],
)


# ──────────────────────────────────────────
# Registry
# ──────────────────────────────────────────

ALL_MODELS: list[ModelBaseline] = [
    CLAUDE_OPUS_4, CLAUDE_SONNET_4, CLAUDE_HAIKU_45,
    GPT_4O, GPT_4O_MINI, O1, O3_MINI, GPT_35_TURBO,
    GEMINI_25_PRO, GEMINI_20_FLASH,
    DALLE3, JIMENG_50, NANO_BANANA_PRO,
]


def find_baseline(model_name: str) -> ModelBaseline | None:
    """Find a baseline by name or alias."""
    model_name_lower = model_name.lower()
    for baseline in ALL_MODELS:
        if baseline.name.lower() == model_name_lower:
            return baseline
        if any(alias.lower() == model_name_lower for alias in baseline.known_aliases):
            return baseline
    return None


def find_closest_by_capability(scores: dict[str, int]) -> list[tuple[ModelBaseline, float]]:
    """Find models closest to given capability scores. Returns (model, distance) sorted."""
    results = []
    for baseline in ALL_MODELS:
        if not baseline.reasoning_score:  # Skip image-only models
            continue
        dist = 0
        count = 0
        for key, val in scores.items():
            ref = getattr(baseline, key, None)
            if ref is not None and val is not None:
                dist += (ref - val) ** 2
                count += 1
        if count > 0:
            results.append((baseline, (dist / count) ** 0.5))
    return sorted(results, key=lambda x: x[1])
