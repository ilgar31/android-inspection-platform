from decimal import Decimal, localcontext

from .models import Statistics


def percentile(values: list[Decimal], fraction: Decimal) -> Decimal:
    """Inclusive linear interpolation (Hyndman-Fan type 7), with Decimal throughout."""
    with localcontext() as context:
        context.prec = 50
        position = Decimal(len(values) - 1) * fraction
        low = int(position)
        high = min(low + 1, len(values) - 1)
        return values[low] + (values[high] - values[low]) * (position - low)


def describe(prices: list[Decimal]) -> Statistics:
    values = sorted(prices)
    if not values:
        return Statistics(count=0)
    return Statistics(
        count=len(values),
        minimum=values[0],
        maximum=values[-1],
        median=percentile(values, Decimal("0.5")),
        q1=percentile(values, Decimal("0.25")) if len(values) >= 2 else None,
        q3=percentile(values, Decimal("0.75")) if len(values) >= 2 else None,
    )
