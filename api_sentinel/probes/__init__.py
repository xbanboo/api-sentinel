"""Detection probes for API Sentinel."""

from dataclasses import dataclass, field
from enum import Enum


class Verdict(Enum):
    PASS = "pass"       # No anomaly detected
    WARN = "warn"       # Minor discrepancy
    FAIL = "fail"       # Strong evidence of model swap
    ERROR = "error"     # Probe couldn't run
    SKIP = "skip"       # Not applicable


@dataclass
class TokenUsage:
    """Track token consumption for a probe run."""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    request_count: int = 0

    def add(self, usage: dict):
        """Accumulate from an API response usage dict."""
        self.prompt_tokens += usage.get("prompt_tokens", 0) or usage.get("input_tokens", 0) or 0
        self.completion_tokens += usage.get("completion_tokens", 0) or usage.get("output_tokens", 0) or 0
        self.total_tokens = self.prompt_tokens + self.completion_tokens
        self.request_count += 1


@dataclass
class ProbeResult:
    """Result from a single detection probe."""
    probe_name: str
    verdict: Verdict
    confidence: float = 0.0            # 0.0 to 1.0
    summary: str = ""
    details: list[str] = field(default_factory=list)
    suspected_model: str = ""          # If swap detected, what it likely is
    limitations: list[str] = field(default_factory=list)  # Known limitations of this probe
    tokens: TokenUsage = field(default_factory=TokenUsage)
    raw_data: dict = field(default_factory=dict)


class BaseProbe:
    """Base class for detection probes."""
    name: str = "base"
    icon: str = "🔍"

    def run(self, client, model: str, rounds: int = 3, **kwargs) -> ProbeResult:
        raise NotImplementedError
