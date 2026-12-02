__all__ = (
    "DateTimeLike",
    "STRPTIME_FORMATS",
    "parse",
    "now",
    "timestamp",
    "isoformat",
    "last_day",
    "offset",
    "count",
    "range",
)

import calendar
import datetime as dt
import math
import zoneinfo
from collections.abc import Iterator, Sequence
from typing import Final, TypeAlias

DateTimeLike: TypeAlias = str | dt.time | dt.date | dt.datetime

STRPTIME_FORMATS: Final[tuple[str, ...]] = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d_%H:%M:%S",
    "%Y-%m-%d-%H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d_%H:%M",
    "%Y-%m-%d-%H:%M",
    "%Y%m%d %H%M%S",
    "%Y%m%d_%H%M%S",
    "%Y%m%d-%H%M%S",
    "%Y%m%d %H%M",
    "%Y%m%d_%H%M",
    "%Y%m%d-%H%M",
    "%d-%m-%Y %H:%M:%S",
    "%d-%m-%Y %H:%M",
    "%Y%m%d",
    "%Y.%m.%d",
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d.%m.%Y",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%H%M",
    "%H:%M",
    "%H%M%S",
    "%H:%M:%S",
    "T%H%M",
    "T%H:%M",
    "T%H%M%S",
    "T%H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M:%S%z",
    "%Y-%m-%dT%H:%M:%S%Z",
    "%Y-%m-%dT%H:%M:%S%Z%z",
)

VALID_OFFSET_UNITS: Final[frozenset[str]] = frozenset(
    {
        "weeks",
        "days",
        "hours",
        "minutes",
        "seconds",
        "microseconds",
        "milliseconds",
    }
)


def parse(
    value: DateTimeLike,
    formats: str | Sequence[str] | None = None,
) -> dt.datetime:
    """Return a datetime.datetime parsed from a datetime, date, time, or string."""
    if isinstance(value, dt.datetime):
        return value

    if isinstance(value, dt.date):
        return dt.datetime.combine(value, dt.time.min)

    if isinstance(value, dt.time):
        return dt.datetime.combine(dt.date(1900, 1, 1), value)

    if not isinstance(value, str):
        raise TypeError(f"unsupported type for value {type(value).__name__!r}")

    if isinstance(formats, str):
        try:
            return dt.datetime.strptime(value, formats)
        except ValueError as exc:
            raise ValueError(f"{value=!r} does not match format={formats!r}") from exc

    if value.endswith("Z") and len(value) > 1:
        value = value[:-1] + "+00:00"

    try:
        return dt.datetime.fromisoformat(value)
    except ValueError:
        # error is expected - try next strategy
        pass

    patterns = tuple(formats) if formats is not None else STRPTIME_FORMATS

    for pattern in patterns:
        candidates = (
            (pattern, f"{pattern}.%f") if pattern.endswith("%S") else (pattern,)
        )
        for candidate in candidates:
            try:
                return dt.datetime.strptime(value, candidate)
            except ValueError:
                continue

    raise ValueError(f"unable to parse {value=!r}")


def now(timezone: str | dt.tzinfo | None = None) -> dt.datetime:
    """Return a timezone-aware datetime for the specified or local timezone."""
    if timezone is None:
        return dt.datetime.now().astimezone()

    if isinstance(timezone, dt.tzinfo):
        return dt.datetime.now(tz=timezone)

    if not isinstance(timezone, str):
        raise TypeError(f"unsupported type {type(timezone).__name__!r}")

    try:
        return dt.datetime.now(tz=zoneinfo.ZoneInfo(timezone))
    except zoneinfo.ZoneInfoNotFoundError as exc:
        choices = zoneinfo.available_timezones()
        if choices:
            message = f"invalid choice {timezone!r}; expected a value from {choices!r}"
            raise ValueError(message) from exc
        raise LookupError("no timezone names available") from exc


def timestamp(
    timezone: str | dt.tzinfo | None = None, /, fmt: str | None = None
) -> str:
    """Return a timestamp string with timezone info for the specified or local zone."""
    current = now(timezone)
    return current.isoformat() if fmt is None else current.strftime(fmt)


def utc_timestamp_ms() -> str:
    """Return the current UTC time as RFC 3339 timestamp with millisecond precision."""
    return (
        dt.datetime.now(dt.UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def isoformat(value: dt.date | dt.datetime) -> str:
    """Return ISO date when time components are zero, otherwise ISO datetime."""
    if isinstance(value, dt.date) and not isinstance(value, dt.datetime):
        return value.isoformat()

    if (value.hour, value.minute, value.second, value.microsecond) == (0, 0, 0, 0):
        return value.date().isoformat()

    return value.isoformat()


def last_day(value: DateTimeLike) -> dt.datetime:
    """Return the last day of the month which the given date belongs to."""
    value_dt = parse(value)
    tz = getattr(value_dt, "tzinfo", None)
    _, day_count = calendar.monthrange(value_dt.year, value_dt.month)
    return dt.datetime(value_dt.year, value_dt.month, day_count, tzinfo=tz)


def offset(reference: DateTimeLike, value: int | float, unit: str) -> dt.datetime:
    """Return a datetime offset by finite integer or float units from reference."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(
            f"unsupported type {type(value).__name__!r}; expected int or float"
        )
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("offset value must be finite")

    if unit not in VALID_OFFSET_UNITS:
        message = (
            f"invalid choice {unit!r}; expected a value from {VALID_OFFSET_UNITS!r}"
        )
        raise ValueError(message)

    ref_dt = parse(reference)

    return ref_dt + dt.timedelta(**{unit: value})


def count(reference: DateTimeLike, value: int, unit: str) -> Iterator[dt.datetime]:
    """Return an iterator of datetimes from reference, stepping by value and unit."""
    if not isinstance(value, int):
        raise TypeError(f"unsupported type {type(value).__name__!r}; expected int")

    if unit not in VALID_OFFSET_UNITS:
        message = (
            f"invalid choice {unit!r}; expected a value from {VALID_OFFSET_UNITS!r}"
        )
        raise ValueError(message)

    delta = dt.timedelta(**{unit: value})
    current = parse(reference)

    while True:
        yield current
        current = current + delta


def range(
    start: DateTimeLike,
    end: DateTimeLike,
    step: int,
    unit: str,
) -> Iterator[dt.datetime]:
    """Return an iterator of datetimes from start to end at fixed unit steps."""
    if isinstance(step, bool) or not isinstance(step, int):
        raise TypeError(f"unsupported type {type(step).__name__!r}; expected int")
    if step <= 0:
        raise ValueError("range step must be greater than zero")

    start_dt = parse(start)
    end_dt = parse(end)
    if start_dt > end_dt:
        start_dt, end_dt = end_dt, start_dt

    gen = count(start_dt, step, unit)
    for current in gen:
        if current > end_dt:
            break
        yield current
        if current == end_dt:
            break
