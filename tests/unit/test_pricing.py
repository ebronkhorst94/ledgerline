from decimal import Decimal

from ledgerline.llm.client import Usage
from ledgerline.llm.pricing import cost_usd


def test_cost_all_token_kinds() -> None:
    u = Usage(
        input_tokens=1_000_000,
        output_tokens=100_000,
        cache_creation_input_tokens=200_000,
        cache_read_input_tokens=500_000,
    )
    assert cost_usd(u, "claude-opus-5-5") == Decimal("4") + Decimal("2") + Decimal("1") + Decimal(
        "0.10"
    )


def test_cost_unknown_model() -> None:
    assert cost_usd(Usage(input_tokens=10), "claude-mystery") is None


def test_usage_add_and_total() -> None:
    assert (Usage(input_tokens=1, output_tokens=2) + Usage(cache_read_input_tokens=3)).total == 6
