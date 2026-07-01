"""Unit tests for application/services/pricing.py — estimate_generation_cost_usd.

Tests verify:
  - Sonnet 4-6 with 1M + 1M tokens → 18.0 USD
  - 2000 input + 500 output → 0.0135 USD (approx)
  - 0 tokens → 0.0 USD
  - Unknown model uses default (1M input → 3.0 USD)
  - model=None uses default (1M output → 15.0 USD)
"""

from __future__ import annotations

import pytest

from mobeats_kb.application.services.pricing import estimate_generation_cost_usd


class TestEstimateGenerationCostUsd:
    """Tests for the pure pricing estimation function."""

    def test_sonnet_4_6_one_million_each_is_eighteen(self):
        """us.anthropic.claude-sonnet-4-6 with 1M in + 1M out = 3.0 + 15.0 = 18.0 USD."""
        cost = estimate_generation_cost_usd(
            model="us.anthropic.claude-sonnet-4-6",
            input_tokens=1_000_000,
            output_tokens=1_000_000,
        )
        assert cost == pytest.approx(18.0)

    def test_sonnet_4_6_typical_request(self):
        """2000 input + 500 output = (2000/1M)*3 + (500/1M)*15 = 0.006 + 0.0075 = 0.0135 USD."""
        cost = estimate_generation_cost_usd(
            model="us.anthropic.claude-sonnet-4-6",
            input_tokens=2000,
            output_tokens=500,
        )
        assert cost == pytest.approx(0.0135)

    def test_zero_tokens_returns_zero(self):
        """0 input + 0 output = 0.0 USD."""
        cost = estimate_generation_cost_usd(
            model="us.anthropic.claude-sonnet-4-6",
            input_tokens=0,
            output_tokens=0,
        )
        assert cost == 0.0

    def test_unknown_model_uses_default_input_rate(self):
        """Unknown model id uses default rate (3.0/1M input). 1M input → 3.0 USD."""
        cost = estimate_generation_cost_usd(
            model="some-unknown-model",
            input_tokens=1_000_000,
            output_tokens=0,
        )
        assert cost == pytest.approx(3.0)

    def test_none_model_uses_default_output_rate(self):
        """model=None uses default rate (15.0/1M output). 1M output → 15.0 USD."""
        cost = estimate_generation_cost_usd(
            model=None,
            input_tokens=0,
            output_tokens=1_000_000,
        )
        assert cost == pytest.approx(15.0)

    def test_anthropic_prefix_model_same_rates(self):
        """anthropic.claude-sonnet-4-6 (no 'us.' prefix) uses same rates."""
        cost = estimate_generation_cost_usd(
            model="anthropic.claude-sonnet-4-6",
            input_tokens=1_000_000,
            output_tokens=1_000_000,
        )
        assert cost == pytest.approx(18.0)

    def test_bedrock_v2_model_same_rates(self):
        """anthropic.claude-3-5-sonnet-20241022-v2:0 also uses (3.0, 15.0)."""
        cost = estimate_generation_cost_usd(
            model="anthropic.claude-3-5-sonnet-20241022-v2:0",
            input_tokens=1_000_000,
            output_tokens=0,
        )
        assert cost == pytest.approx(3.0)

    def test_haiku_4_5_us_profile_rates(self):
        """us.anthropic.claude-haiku-4-5: 1M in + 1M out = 1.0 + 5.0 = 6.0 USD."""
        cost = estimate_generation_cost_usd(
            model="us.anthropic.claude-haiku-4-5",
            input_tokens=1_000_000,
            output_tokens=1_000_000,
        )
        assert cost == pytest.approx(6.0)

    def test_haiku_4_5_versioned_bedrock_id_rates(self):
        """anthropic.claude-haiku-4-5-20251001-v1:0: 1M input → 1.0 USD."""
        cost = estimate_generation_cost_usd(
            model="anthropic.claude-haiku-4-5-20251001-v1:0",
            input_tokens=1_000_000,
            output_tokens=0,
        )
        assert cost == pytest.approx(1.0)

    def test_haiku_4_5_us_versioned_profile_rates(self):
        """us.anthropic.claude-haiku-4-5-20251001-v1:0 (el US inference profile REAL que usa
        el deploy) → 1M in + 1M out = 6.0 USD. Es el id que el badge mostrará en producción."""
        cost = estimate_generation_cost_usd(
            model="us.anthropic.claude-haiku-4-5-20251001-v1:0",
            input_tokens=1_000_000,
            output_tokens=1_000_000,
        )
        assert cost == pytest.approx(6.0)
