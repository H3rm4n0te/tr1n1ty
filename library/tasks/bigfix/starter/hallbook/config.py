"""Venue-wide settings. Every module reads its constants from here; nothing else
should hard-code a rate, an offset or a limit."""

VENUE_NAME = "Riverside Halls"

# The venue keeps a fixed offset from UTC all year round (no daylight saving time).
# Storage and all internal computation use UTC; see timeutil.py and README.md "Time".
VENUE_UTC_OFFSET_MINUTES = -300          # UTC-05:00

CURRENCY = "USD"

# All percentages are stored as basis points: 1 bp = 0.01 %, 10000 bp = 100 %.
TAX_RATE_BP = 825                        # 8.25 % sales tax, charged on invoices only
WEEKEND_SURCHARGE_BP = 1500              # +15 % when a booking starts on a local Saturday/Sunday
TIER_DISCOUNT_BP = {
    "standard": 0,
    "silver": 500,                        # 5 %
    "gold": 1000,                         # 10 %
}

# Booking length rules (minutes).
BOOKING_STEP_MINUTES = 15                # start and end must be on a quarter hour (local time)
MIN_BOOKING_MINUTES = 30
MAX_BOOKING_MINUTES = 72 * 60            # multi-day events up to three days are allowed

# Cancellation refunds: (minimum notice in minutes, refund in bp). Rows are checked in
# order and the first row whose minimum notice is met wins.
CANCELLATION_TIERS = (
    (72 * 60, 10000),                    # 72 h or more before the start: full refund
    (24 * 60, 5000),                     # 24 h or more: half
    (0, 0),                              # less than 24 h: nothing
)

# Listing / search.
DEFAULT_PAGE_SIZE = 10
MAX_PAGE_SIZE = 100

# Generated ids look like B0001, C0042 ...
ID_WIDTH = 4
ID_PREFIX = {"bookings": "B", "customers": "C"}

TIERS = tuple(TIER_DISCOUNT_BP)
BOOKING_STATUSES = ("confirmed", "cancelled")
