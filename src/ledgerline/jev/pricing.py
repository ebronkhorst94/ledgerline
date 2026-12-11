from decimal import Decimal

from pydantic import BaseModel

from ledgerline.jev.schema import JevUsage


class JevPrice(BaseModel):
    """USD per million tokens."""

    input: Decimal
    output: Decimal


# typesafe.ai/pricing + docs.typesafe.ai/pricing, read 2026-12-11: output tokens free.
_JEV_1 = JevPrice(input=Decimal("0.042"), output=Decimal(0))

PRICES: dict[str, JevPrice] = {
    "jev-1.14.0": _JEV_1,
    "jev-1.13.0": _JEV_1,
}


def jev_cost_usd(usage: JevUsage, model: str) -> Decimal | None:
    price = PRICES.get(model)
    if price is None:
        return None
    return (price.input * usage.input_tokens + price.output * usage.output_tokens) / Decimal(
        1_000_000
    )
