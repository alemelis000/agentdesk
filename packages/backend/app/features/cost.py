import time
from dataclasses import dataclass, field

# USD per 1 million tokens
PRICE_TABLE: dict[str, dict[str, dict[str, float]]] = {
    "openai": {
        "gpt-4o": {"input": 2.50, "output": 10.00},
        "gpt-4o-mini": {"input": 0.15, "output": 0.60},
        "gpt-4-turbo": {"input": 10.00, "output": 30.00},
        "gpt-3.5-turbo": {"input": 0.50, "output": 1.50},
    },
    "anthropic": {
        "claude-opus-4-7": {"input": 15.00, "output": 75.00},
        "claude-sonnet-4-6": {"input": 3.00, "output": 15.00},
        "claude-haiku-4-5-20251001": {"input": 0.80, "output": 4.00},
        "claude-3-5-sonnet-20241022": {"input": 3.00, "output": 15.00},
        "claude-3-haiku-20240307": {"input": 0.25, "output": 1.25},
        "claude-3-opus-20240229": {"input": 15.00, "output": 75.00},
    },
}

_FALLBACK_PRICES = {"input": 3.00, "output": 15.00}


@dataclass
class ApiCall:
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float
    timestamp: float = field(default_factory=time.time)


class CostTracker:
    def __init__(self) -> None:
        self._calls: list[ApiCall] = []

    def record(self, provider: str, model: str, input_tokens: int, output_tokens: int) -> ApiCall:
        prices = PRICE_TABLE.get(provider, {}).get(model, _FALLBACK_PRICES)
        cost = (input_tokens * prices["input"] + output_tokens * prices["output"]) / 1_000_000
        call = ApiCall(provider=provider, model=model, input_tokens=input_tokens, output_tokens=output_tokens, cost_usd=cost)
        self._calls.append(call)
        return call

    def get_stats(self) -> dict:
        total_cost = sum(c.cost_usd for c in self._calls)
        by_provider: dict[str, dict] = {}
        for c in self._calls:
            p = by_provider.setdefault(c.provider, {"calls": 0, "cost_usd": 0.0, "input_tokens": 0, "output_tokens": 0})
            p["calls"] += 1
            p["cost_usd"] = round(p["cost_usd"] + c.cost_usd, 6)
            p["input_tokens"] += c.input_tokens
            p["output_tokens"] += c.output_tokens

        return {
            "total_cost_usd": round(total_cost, 6),
            "total_calls": len(self._calls),
            "total_input_tokens": sum(c.input_tokens for c in self._calls),
            "total_output_tokens": sum(c.output_tokens for c in self._calls),
            "by_provider": by_provider,
            "recent": [
                {
                    "provider": c.provider,
                    "model": c.model,
                    "input_tokens": c.input_tokens,
                    "output_tokens": c.output_tokens,
                    "cost_usd": round(c.cost_usd, 6),
                    "timestamp": c.timestamp,
                }
                for c in self._calls[-100:]
            ],
        }

    def reset(self) -> None:
        self._calls.clear()
