import decimal
from decimal import ROUND_HALF_UP, Decimal
from typing import Tuple

decimal.getcontext().prec = 60

TOLERANCE = Decimal("0.01")
SPECULATOR_RATIO = Decimal("1.10")
ACCOUNT_TYPES = ("speculator", "hedge", "member")
KINDS = ("long_option", "short_option", "future")
STYLES = ("equity", "futures")


def cents(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def show(value: Decimal) -> str:
    return format(cents(value), "f")


def same(a: Decimal, b: Decimal) -> bool:
    return abs(cents(a) - cents(b)) <= TOLERANCE


def pod_sum(alpha: Decimal, hvar: Decimal, svar: Decimal, vum: Decimal, tlc: Decimal) -> Decimal:
    return cents(alpha * hvar + (Decimal(1) - alpha) * svar + vum + tlc)


def cap_applies(positions: Tuple[Tuple[str, str], ...]) -> bool:
    return len(positions) > 0 and all(kind == "long_option" and style == "equity" for kind, style in positions)


def initial_expected(account_type: str, maintenance: Decimal) -> Decimal:
    if account_type == "speculator":
        return cents(maintenance * SPECULATOR_RATIO)
    return cents(maintenance)
