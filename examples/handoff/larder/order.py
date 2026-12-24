"""Put the pantry in the order to use it: soonest date first, food with no date last."""
import datetime

from larder.settings import USE_SOON_DAYS


def use_first(rows):
    return sorted(rows, key=lambda row: (row[1] is None, row[1] or datetime.date.max, row[0]))


def use_soon(rows, today):
    limit = today + datetime.timedelta(days=USE_SOON_DAYS)
    return [name for name, day in use_first(rows) if day is not None and day <= limit]
