"""ExpertSI v1. The reference is immutable."""

from decimal import Decimal, ROUND_HALF_UP, localcontext

UNITS = {symbol: Decimal(scale) for symbol, scale in (
    ("μBr", ".09"), ("mBr", "90"), ("Br", "90000"),
    ("kBr", "90000000"), ("MBr", "90000000000"),
)}


def convert(value, source="lines", target="Br"):
    value = Decimal(str(value))
    if not value.is_finite():
        raise ValueError("A finite number is required")
    scales = {"lines": Decimal(1), **UNITS}
    aliases = {"uBr": "μBr", "µBr": "μBr"}
    with localcontext() as context:
        context.prec = max(40, len(value.as_tuple().digits) + 32)
        return value * scales[aliases.get(source, source)] / scales[aliases.get(target, target)]


def best_unit(lines):
    magnitude = abs(Decimal(str(lines)))
    return next((unit for unit in reversed(UNITS) if magnitude >= UNITS[unit]), "μBr" if magnitude else "Br")


def display(lines, unit="auto", precision=2, locale="en"):
    automatic = unit == "auto"
    unit = best_unit(lines) if automatic else unit
    with localcontext() as context:
        context.prec = max(40, len(str(lines)) + 32)
        value = convert(lines, "lines", unit).quantize(Decimal(1).scaleb(-precision), rounding=ROUND_HALF_UP)
        if automatic and abs(value) >= 1000 and unit != "MBr":
            units = list(UNITS)
            unit = units[units.index(unit) + 1]
            value = convert(lines, "lines", unit).quantize(Decimal(1).scaleb(-precision), rounding=ROUND_HALF_UP)
    number = f"{value:,}"
    if locale == "ru":
        number = number.translate(str.maketrans({",": "\u202f", ".": ","}))
    return f"{number} {unit}"
