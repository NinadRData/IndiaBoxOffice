import math
import re


NUMBER = re.compile(
    r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3})"
    r"(?:\.[0-9]+)?"
)
CRORE_UNITS = {"cr", "crore", "crores"}
LAKH_UNITS = {"l", "lakh", "lakhs"}


def parse_crore_amount(raw, unit="Cr"):
    """Read a rupee amount in crore, rejecting malformed digit grouping."""
    raw = raw.strip()
    unit = unit.lower()
    if not NUMBER.fullmatch(raw) or unit not in CRORE_UNITS | LAKH_UNITS:
        return None

    value = float(raw.replace(",", ""))
    if not math.isfinite(value):
        return None

    return value / 100 if unit in LAKH_UNITS else value
