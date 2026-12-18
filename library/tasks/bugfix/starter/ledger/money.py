"""Money helpers. All amounts are integer cents."""


def to_cents(text):
    """Parse a decimal amount like '19.99' or '5' into integer cents."""
    text = str(text).strip()
    if not text:
        raise ValueError("empty amount")
    return int(float(text) * 100)


def format_cents(cents):
    """Format integer cents as '1234.50'."""
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}{cents // 100}.{cents % 100:02d}"
