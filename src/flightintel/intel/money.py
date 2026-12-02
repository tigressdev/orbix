"""Decimal money helpers. `None` means UNKNOWN and propagates through every operation: an unknown fee is never zero."""
from decimal import Decimal, ROUND_HALF_EVEN, InvalidOperation

CENT = Decimal("0.01")
RATE = Decimal("0.0001")


def D(x):
    """Exact Decimal from int/str/float/Decimal (floats go through str to avoid binary artefacts). None stays None."""
    if x is None:
        return None
    if isinstance(x, Decimal):
        return x
    try:
        return Decimal(str(x))                      # machine strings only; locale text goes through parse_locale_amount
    except InvalidOperation as e:
        raise ValueError(f"not a number: {x!r}") from e


def parse_locale_amount(text):
    """'1.471' (pt-BR thousands) / '308,99' / '1,249.00' / '3.311,19' -> Decimal. Decimal-separator normalization."""
    t = str(text).strip().replace(" ", "").replace(" ", "")
    for sym in ("R$", "BRL", "USD", "EUR", "US$", "$", "€", "₽", "RUB"):
        t = t.replace(sym, "")
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif "," in t:
        head, _, tail = t.rpartition(",")
        t = f"{head.replace(',', '')}.{tail}" if len(tail) in (1, 2) else t.replace(",", "")
    elif t.count(".") == 1 and len(t.split(".")[1]) == 3:
        t = t.replace(".", "")                      # '1.471' is one thousand four hundred seventy-one, not 1.471
    elif t.count(".") > 1:
        t = t.replace(".", "")
    return Decimal(t)


def add(*xs):
    """Sum; UNKNOWN (None) if any term is unknown."""
    if any(x is None for x in xs):
        return None
    return sum((D(x) for x in xs), Decimal(0))


def mul(a, b):
    return None if a is None or b is None else D(a) * D(b)


def div(a, b):
    if a is None or b is None or D(b) == 0:
        return None
    return D(a) / D(b)


def sub(a, b):
    return None if a is None or b is None else D(a) - D(b)


def q2(x):
    return None if x is None else D(x).quantize(CENT, rounding=ROUND_HALF_EVEN)


def q4(x):
    return None if x is None else D(x).quantize(RATE, rounding=ROUND_HALF_EVEN)


def pct(x, nd=2):
    """Ratio -> percent Decimal, e.g. 0.535 -> 53.50."""
    return None if x is None else (D(x) * 100).quantize(Decimal(1).scaleb(-nd), rounding=ROUND_HALF_EVEN)


def fmt(x, nd=2):
    return "UNKNOWN" if x is None else f"{D(x):.{nd}f}"
