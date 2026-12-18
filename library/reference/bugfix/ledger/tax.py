"""Tax rates by region, in percent."""
from .rounding import round_cents

RATES = {
    "none": 0.0,
    "ca": 7.25,
    "ny": 4.0,
    "tx": 6.25,
}


def tax_for(region, taxable_cents):
    try:
        rate = RATES[region]
    except KeyError:
        raise ValueError(f"unknown region {region!r}")
    return round_cents(taxable_cents * rate / 100)
