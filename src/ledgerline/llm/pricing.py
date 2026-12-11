from decimal import Decimal

from pydantic import BaseModel

from ledgerline.llm.client import Usage


class Price(BaseModel):
    """USD per million tokens."""

    input: Decimal
    output: Decimal
    cache_write: Decimal
    cache_read: Decimal


# cache write = 1.25 x input (5-minute TTL)
PRICES: dict[str, Price] = {
    "claude-opus-5-5": Price(
        input=Decimal(4), output=Decimal(20), cache_write=Decimal(5), cache_read=Decimal("0.20")
    ),
}


def cost_usd(usage: Usage, model: str) -> Decimal | None:
    price = PRICES.get(model)
    if price is None:
        return None
    return (
        price.input * usage.input_tokens
        + price.output * usage.output_tokens
        + price.cache_write * usage.cache_creation_input_tokens
        + price.cache_read * usage.cache_read_input_tokens
    ) / Decimal(1_000_000)
