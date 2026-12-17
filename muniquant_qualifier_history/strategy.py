"""Practice S01. Pure decision shared by the replay and the bot."""
from datetime import date
from statistics import mean, stdev

DAYS = ("Mon", "Wed", "Thu")
LONG = 2
SHORT = -3
LOT = 25
CAP = 0.20
LOSS_LIMIT = 0.04
INITIAL = 1_000_000
BARS = 2040
START = date(2026, 12, 16)
HORIZONS = (60, 120, 180)


def tilt(closes):
    """Fade extreme daily prices. Include the just closed day, never tomorrow."""
    if len(closes) < max(HORIZONS):
        raise ValueError("180 daily closes required")
    values = []
    for k in HORIZONS:
        window = closes[-k:]
        sd = stdev(window)
        values.append((mean(window) - closes[-1]) / sd if sd else 0.)
    return max(-2, min(2, round(mean(values))))


def daily_target(weekday, opening, headlines, closes):
    if not opening.endswith(" 08:00"):
        return 0
    core = signal(weekday, opening, headlines)
    if weekday in DAYS and not core:
        return 0
    return min(LONG, max(SHORT, core + tilt(closes)))


def signal(weekday, opening, headlines):
    """Only headlines already tradable at this exact opening may be used."""
    if weekday not in DAYS or not opening.endswith(" 08:00"):
        return 0
    pre = [n for n in headlines if n.get("tradable_from_bar") == opening
           and n.get("window") == "pre_open" and n.get("timestamp", "")[:10] == opening[:10]
           and n["timestamp"] < opening]
    # Missing data is not evidence that an inventory headline was absent.
    if not pre or any(not n.get("category") or n.get("sentiment") not in
                      ("positive", "negative") for n in pre):
        return 0
    if any(n["category"] == "INVENTORIES" and n["sentiment"] == "negative" for n in pre):
        return LONG
    return SHORT


def sized(requested, mid, equity):
    if equity <= INITIAL * (1 - LOSS_LIMIT) or mid <= 0:
        return 0
    limit = int(CAP * equity / (LOT * mid * 1.00025))
    return max(-limit, min(limit, requested))
