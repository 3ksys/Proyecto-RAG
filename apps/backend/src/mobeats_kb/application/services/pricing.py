"""Pricing estimation for LLM generation costs.

Pure module — no I/O, no infrastructure imports, no vendor SDKs.

Provides a single function ``estimate_generation_cost_usd`` that computes an
approximate USD cost from token usage reported by the LLM adapter. Intended for
display purposes in the chat UI; NOT a source of billing truth.

Pricing table: Amazon Bedrock, Claude models (verified 2026-06).
Claude on Bedrock = same price as the Anthropic API directly.
Inference profiles with the "us." prefix carry NO extra premium.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Rate table: (input_rate_per_1M, output_rate_per_1M) in USD
# ---------------------------------------------------------------------------

#: Rates per 1 000 000 tokens in USD for known model ids.
#: Keys are Bedrock model ids / cross-region inference profile ids.
_RATES_USD_PER_1M: dict[str, tuple[float, float]] = {
    # Claude Sonnet 4.6 — cross-region inference profile (us. prefix, no premium)
    "us.anthropic.claude-sonnet-4-6": (3.00, 15.00),
    # Claude Sonnet 4.6 — direct model id (Anthropic API / Bedrock without profile)
    "anthropic.claude-sonnet-4-6": (3.00, 15.00),
    # Claude 3.5 Sonnet v2 — stable widely-available Bedrock model
    "anthropic.claude-3-5-sonnet-20241022-v2:0": (3.00, 15.00),
    # Claude Haiku 4.5 — cheaper tier for the high-volume nodes (query_analyzer +
    # generator). ~3x cheaper output than Sonnet. The US inference-profile id below is the one
    # the deploy actually uses (values-dev bedrockFastModelId); the others cover aliases.
    "us.anthropic.claude-haiku-4-5-20251001-v1:0": (1.00, 5.00),
    "us.anthropic.claude-haiku-4-5": (1.00, 5.00),
    "anthropic.claude-haiku-4-5": (1.00, 5.00),
    "anthropic.claude-haiku-4-5-20251001-v1:0": (1.00, 5.00),
}

#: Default rates used when the model id is unknown or None.
_DEFAULT_RATE: tuple[float, float] = (3.00, 15.00)


def estimate_generation_cost_usd(
    model: str | None,
    input_tokens: int,
    output_tokens: int,
) -> float:
    """Estimate the USD cost of an LLM generation call.

    Looks up ``model`` in the internal rate table. Falls back to the default
    rate ``(3.00, 15.00)`` per 1 000 000 tokens for unknown or ``None`` models.

    Formula::

        cost = (input_tokens / 1_000_000) * input_rate
              + (output_tokens / 1_000_000) * output_rate

    Args:
        model: Bedrock model id or inference profile id (e.g.
            ``"us.anthropic.claude-sonnet-4-6"``). ``None`` uses the default rate.
        input_tokens: Number of input tokens consumed.
        output_tokens: Number of output tokens generated.

    Returns:
        Estimated cost in USD as a ``float``. Returns ``0.0`` when both token
        counts are zero.

    Note:
        This is an ESTIMATION for UI display purposes only — not a source of
        billing truth. Actual charges may differ due to caching discounts,
        Bedrock provisioned throughput pricing, or rate changes not yet reflected
        here.
    """
    in_rate, out_rate = _RATES_USD_PER_1M.get(model or "", _DEFAULT_RATE)
    return (input_tokens / 1_000_000) * in_rate + (output_tokens / 1_000_000) * out_rate
