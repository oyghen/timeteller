__all__ = ("Duration", "Stopwatch", "datesub", "parse", "offset")

import datetime as dt
import logging
import math
from collections.abc import Callable, Sequence
from contextlib import ContextDecorator
from dataclasses import dataclass, field

import duckdb
from dateutil import parser
from dateutil.relativedelta import relativedelta

import timeteller as tt
from timeteller.core import DateTimeLike

logger = logging.getLogger(__name__)

VALID_DATE_PARTS: frozenset[str] = frozenset(
    {
        "millennium",
        "millennia",
        "century",
        "centuries",
        "decade",
        "decades",
        "dec",
        "decs",
        "year",
        "years",
        "y",
        "yr",
        "yrs",
        "quarter",
        "quarters",
        "qtr",
        "month",
        "months",
        "mon",
        "mons",
        "week",
        "weeks",
        "w",
        "wks",
        "day",
        "days",
        "d",
        "dayofmonth",
        "hour",
        "hours",
        "h",
        "hr",
        "hrs",
        "minute",
        "minutes",
        "m",
        "min",
        "mins",
        "second",
        "seconds",
        "s",
        "sec",
        "secs",
        "millisecond",
        "milliseconds",
        "ms",
        "microsecond",
        "microseconds",
        "us",
    }
)


@dataclass(frozen=True, slots=True)
class Duration:
    """Non-negative length of time that elapsed between two dates or times.

    Examples
    --------
    >>> import timeteller as tt
    >>> duration = tt.plus.Duration("2024-07-01 13:00:00", "2024-08-02 14:00:01")
    >>> duration
    Duration(2024-07-01T13:00:00, 2024-08-02T14:00:01)
    >>> duration.is_zero
    False
    >>> duration.as_default()
    '1mo 1d 1h 1s'
    >>> duration.as_default() == str(duration)
    True
    >>> duration.as_compact_days()
    '32d 1h 1s'
    >>> duration.as_compact_weeks()
    '1mo 1d 1h 1s'
    >>> duration.as_iso()
    'P1M1DT1H1S'
    >>> duration.as_total_seconds()
    '2_768_401s'
    """

    start_dt: dt.datetime
    end_dt: dt.datetime
    delta: relativedelta = field(repr=False)

    def __init__(self, start: DateTimeLike, end: DateTimeLike):
        start_dt = parse(start)
        end_dt = parse(end)

        if end_dt < start_dt:
            start_dt, end_dt = end_dt, start_dt

        object.__setattr__(self, "start_dt", start_dt)
        object.__setattr__(self, "end_dt", end_dt)
        object.__setattr__(self, "delta", relativedelta(end_dt, start_dt))

    @property
    def years(self) -> int:
        """Return the number of whole years between start and end datetime values."""
        return self.delta.years

    @property
    def months(self) -> int:
        """Return the number of whole months (excluding years)."""
        return self.delta.months

    @property
    def days(self) -> int:
        """Return the number of days (excluding months and years)."""
        return self.delta.days

    @property
    def hours(self) -> int:
        """Return the number of hours (excluding days)."""
        return self.delta.hours

    @property
    def minutes(self) -> int:
        """Return the number of minutes (excluding hours)."""
        return self.delta.minutes

    @property
    def seconds(self) -> int:
        """Return the remaining whole seconds (excluding minutes)."""
        return self.delta.seconds

    @property
    def microseconds(self) -> int:
        """Return the number of microseconds (excluding seconds)."""
        return self.delta.microseconds

    @property
    def total_seconds(self) -> float:
        """Return the total duration in seconds."""
        start_is_aware = self.start_dt.utcoffset() is not None
        end_is_aware = self.end_dt.utcoffset() is not None
        if start_is_aware != end_is_aware:
            raise TypeError("cannot mix naive and timezone-aware datetimes")
        if start_is_aware:
            start_dt = self.start_dt.astimezone(dt.UTC)
            end_dt = self.end_dt.astimezone(dt.UTC)
            return (end_dt - start_dt).total_seconds()
        return (self.end_dt - self.start_dt).total_seconds()

    @property
    def is_zero(self) -> bool:
        """Return True if duration is zero, i.e. all parts are zero.

        Examples
        --------
        >>> import timeteller as tt
        >>> duration = tt.plus.Duration("13:00:00", "13:00:00")
        >>> duration.is_zero
        True
        """
        parts = (
            self.years,
            self.months,
            self.days,
            self.hours,
            self.minutes,
            self.seconds,
            self.microseconds,
        )
        return all(v == 0 for v in parts)

    @property
    def formatted_seconds(self) -> str:
        """Return seconds and microseconds as a formatted string.

        Examples
        --------
        >>> import timeteller as tt
        >>> duration = tt.plus.Duration("13:00:00", "13:00:00.123456")
        >>> duration.seconds, duration.microseconds, duration.formatted_seconds
        (0, 123456, '0.123456')

        >>> duration = tt.plus.Duration("13:00:00", "13:00:01")
        >>> duration.seconds, duration.microseconds, duration.formatted_seconds
        (1, 0, '1')

        >>> duration = tt.plus.Duration("13:00:00", "13:00:01.234")
        >>> duration.seconds, duration.microseconds, duration.formatted_seconds
        (1, 234000, '1.234')
        """
        if self.microseconds:
            value = f"{self.seconds}.{self.microseconds:06d}".rstrip("0")
            return value.rstrip(".")
        if self.seconds:
            return str(self.seconds)
        return "0"

    def as_default(self) -> str:
        """Return duration as a human-readable string.

        Examples
        --------
        >>> import timeteller as tt
        >>> duration = tt.plus.Duration("2024-07-01T13:00:00", "2025-07-01T14:01:01")
        >>> duration.as_default()
        '1y 1h 1m 1s'

        >>> duration = tt.plus.Duration("2024-07-01T13:00:00", "2025-07-09T14:01:01")
        >>> duration.as_default()
        '1y 8d 1h 1m 1s'
        """
        parts: list[str] = []

        if self.years:
            parts.append(f"{self.years}y")
        if self.months:
            parts.append(f"{self.months}mo")
        if self.days:
            parts.append(f"{self.days}d")
        if self.hours:
            parts.append(f"{self.hours}h")
        if self.minutes:
            parts.append(f"{self.minutes}m")

        seconds_part = self._get_seconds_part(len(parts))
        if seconds_part:
            parts.append(seconds_part)

        return " ".join(parts)

    def as_compact_days(self) -> str:
        """Return a compact human-readable duration with days as the largest unit.

        Examples
        --------
        >>> import timeteller as tt
        >>> duration = tt.plus.Duration("2024-07-01T13:00:00", "2025-07-01T14:01:01")
        >>> duration.as_compact_days()
        '365d 1h 1m 1s'

        >>> duration = tt.plus.Duration("2024-07-01T13:00:00", "2025-07-09T14:01:01")
        >>> duration.as_compact_days()
        '373d 1h 1m 1s'
        """
        total_microseconds = int(round(self.total_seconds * 1_000_000))
        seconds, microseconds = divmod(total_microseconds, 1_000_000)
        minutes, seconds = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)
        days, hours = divmod(hours, 24)

        parts: list[str] = []

        if days:
            parts.append(f"{days}d")
        if hours:
            parts.append(f"{hours}h")
        if minutes:
            parts.append(f"{minutes}m")

        if seconds or microseconds:
            if microseconds:
                seconds_text = f"{seconds}.{microseconds:06d}".rstrip("0").rstrip(".")
            else:
                seconds_text = str(seconds)
            parts.append(f"{seconds_text}s")

        return " ".join(parts)

    def as_compact_weeks(self) -> str:
        """Return duration as a compact human-readable string including weeks.

        Examples
        --------
        >>> import timeteller as tt
        >>> duration = tt.plus.Duration("2024-07-01T13:00:00", "2025-07-01T14:01:01")
        >>> duration.as_compact_weeks()
        '1y 1h 1m 1s'

        >>> duration = tt.plus.Duration("2024-07-01T13:00:00", "2025-07-09T14:01:01")
        >>> duration.as_compact_weeks()
        '1y 1w 1d 1h 1m 1s'
        """
        weeks, days = divmod(self.delta.days, 7)

        parts: list[str] = []

        if self.years:
            parts.append(f"{self.years}y")
        if self.months:
            parts.append(f"{self.months}mo")
        if weeks:
            parts.append(f"{weeks}w")
        if days:
            parts.append(f"{days}d")
        if self.hours:
            parts.append(f"{self.hours}h")
        if self.minutes:
            parts.append(f"{self.minutes}m")

        seconds_part = self._get_seconds_part(len(parts))
        if seconds_part:
            parts.append(seconds_part)

        return " ".join(parts)

    def as_iso(self) -> str:
        """Return duration as an ISO 8601 duration string.

        Examples
        --------
        >>> import timeteller as tt
        >>> duration = tt.plus.Duration("2024-07-01T13:00:00", "2025-07-01T14:01:01")
        >>> duration.as_iso()
        'P1YT1H1M1S'

        >>> duration = tt.plus.Duration("2024-07-01T13:00:00", "2025-07-09T14:01:01")
        >>> duration.as_iso()
        'P1Y8DT1H1M1S'
        """
        date_parts = []
        time_parts = []

        if self.years:
            date_parts.append(f"{self.years}Y")
        if self.months:
            date_parts.append(f"{self.months}M")
        if self.days:
            date_parts.append(f"{self.days}D")

        if self.hours:
            time_parts.append(f"{self.hours}H")
        if self.minutes:
            time_parts.append(f"{self.minutes}M")

        seconds_part = self._get_seconds_part(len(time_parts), unit="S")
        if seconds_part != "0S":
            time_parts.append(seconds_part)

        if len(date_parts) == 0 and len(time_parts) == 0:
            time_parts.append("0S")

        result = ["P", *date_parts]
        if time_parts:
            result.append("T")
            result.extend(time_parts)

        return "".join(result)

    def as_total_seconds(self) -> str:
        """Return the total duration in seconds as a string.

        Examples
        --------
        >>> import timeteller as tt
        >>> duration = tt.plus.Duration("2024-07-01T13:00:00", "2025-07-01T14:01:01")
        >>> duration.as_total_seconds()
        '31_539_661s'
        """
        return f"{int(round(self.total_seconds)):_}s"

    def as_custom(self, formatter: Callable[["Duration"], str]) -> str:
        """Return a custom string representation of the Duration object.

        Examples
        --------
        >>> import timeteller as tt
        >>> duration = tt.plus.Duration("2024-07-01T13:00:00", "2025-07-01T14:01:01")
        >>> duration.as_custom(lambda x: f"{x.years}y {x.months}mo {x.days}d")
        '1y 0mo 0d'
        """
        return formatter(self)

    def _get_seconds_part(self, num_parts: int, unit: str = "s") -> str:
        """Return the seconds formatted with the given unit."""
        if self.formatted_seconds != "0":
            return f"{self.formatted_seconds}{unit}"
        return f"0{unit}" if num_parts == 0 else ""

    def __repr__(self) -> str:
        start = tt.core.isoformat(self.start_dt)
        end = tt.core.isoformat(self.end_dt)
        return f"{self.__class__.__name__}({start}, {end})"

    def __str__(self) -> str:
        return self.as_default()


class Stopwatch(ContextDecorator):
    """Measure elapsed wall-clock time.

    Examples
    --------
    >>> import datetime as dt
    >>> import logging
    >>> import time
    >>> import time_machine
    >>> import timeteller as tt
    >>> logging.basicConfig(format="%(levelname)s: %(message)s", level=logging.INFO)

    >>> traveller = time_machine.travel(dt.datetime(2025, 1, 1))
    >>> traveller.start()  # doctest: +SKIP
    >>> with tt.plus.Stopwatch("context manager example") as sw:  # doctest: +SKIP
    ...     time.sleep(0.1)
    ...
    INFO: started 2025-01-01T01:00:00
    INFO: stopped 2025-01-01T01:00:00.105225
    INFO: context manager example took 0.105225s
    >>> traveller.stop()  # doctest: +SKIP
    >>> sw  # doctest: +SKIP
    Stopwatch(2025-01-01T01:00:00, 2025-01-01T01:00:00.105225) took 0.105225s

    >>> traveller = time_machine.travel(dt.datetime(2025, 1, 1))
    >>> traveller.start()  # doctest: +SKIP
    >>> @tt.plus.Stopwatch("decorator example")
    ... def func():
    ...     time.sleep(0.1)
    ...
    >>> func()  # doctest: +SKIP
    INFO: started 2025-01-01T01:00:00
    INFO: stopped 2025-01-01T01:00:00.105315
    INFO: decorator example took 0.105315s
    >>> traveller.stop()  # doctest: +SKIP
    """

    __slots__ = ("_label", "_start", "_duration")

    def __init__(self, label: str | None = None) -> None:
        self._label: str | None = label
        self._start: dt.datetime | None = None
        self._duration: Duration | None = None

    @property
    def label(self) -> str | None:
        """Return the stopwatch label."""
        return self._label

    @property
    def start_dt(self) -> dt.datetime:
        """Return the start datetime."""
        return self.duration.start_dt

    @property
    def end_dt(self) -> dt.datetime:
        """Return the end datetime."""
        return self.duration.end_dt

    @property
    def duration(self) -> Duration:
        """Return the Duration instance."""
        if self._duration is None:
            raise RuntimeError("stopwatch has not been stopped")
        return self._duration

    def __enter__(self) -> "Stopwatch":
        """Start the stopwatch."""
        self._start = dt.datetime.now()
        logger.info("started %s", tt.core.isoformat(self._start))
        return self

    def __exit__(self, exc_type, exc, exc_tb) -> bool:
        """Stop the stopwatch."""
        if self._start is None:
            raise RuntimeError("stopwatch has not been started")

        end_dt = dt.datetime.now()
        logger.info("stopped %s", tt.core.isoformat(end_dt))
        self._duration = Duration(self._start, end_dt)
        if self.label:
            logger.info("%s took %s", self.label, self.duration.as_default())
        else:
            logger.info("took %s", self.duration.as_default())
        return False

    def __repr__(self) -> str:
        start = tt.core.isoformat(self.duration.start_dt)
        end = tt.core.isoformat(self.duration.end_dt)
        dur = self.duration.as_default()
        return f"{self.__class__.__name__}({start}, {end}) took {dur}"

    def __str__(self) -> str:
        dur = self.duration.as_default()
        if self.label:
            return f"{self.label} took {dur}"
        else:
            return f"took {dur}"


def datesub(
    part: str,
    start: DateTimeLike,
    end: DateTimeLike,
) -> int:
    """Return the difference between two dates or times in complete time units.

    Function computes the difference of fully elapsed time units between the start and
    end date/time values using DuckDB's datesub time function for date subtraction.
    [1]_ [2]_

    References
    ----------
    .. [1] "Time Functions: datesub", DuckDB Documentation,
           `<https://duckdb.org/docs/stable/sql/functions/time>`_
    .. [2] "Date Part Functions", DuckDB Documentation,
            `<https://duckdb.org/docs/stable/sql/functions/datepart.html>`_

    Examples
    --------
    >>> import timeteller as tt
    >>> start_time = "2000-01-01 00:00:00.012345"
    >>> end_time = "2025-01-01 23:59:59.123456"
    >>> tt.plus.datesub("decades", start_time, end_time)
    2
    >>> tt.plus.datesub("years", start_time, end_time)
    25
    >>> tt.plus.datesub("quarter", start_time, end_time)
    100
    >>> tt.plus.datesub("months", start_time, end_time)
    300
    >>> tt.plus.datesub("days", start_time, end_time)
    9132
    >>> tt.plus.datesub("hours", start_time, end_time)
    219191
    >>> tt.plus.datesub("minutes", start_time, end_time)
    13151519
    >>> tt.plus.datesub("seconds", start_time, end_time)
    789091199

    >>> tt.plus.datesub("days", "2024-07-01", "2024-07-07")
    6
    """
    if part not in VALID_DATE_PARTS:
        message = (
            f"invalid choice {part!r}; "
            f"expected a value from {sorted(VALID_DATE_PARTS)!r}"
        )
        raise ValueError(message)

    query = f"SELECT datesub('{part}', ?, ?)"
    parameters = parse(start), parse(end)
    row = duckdb.execute(query, parameters).fetchone()
    if row is None:
        raise RuntimeError("DuckDB datesub query returned no result")
    return int(row[0])


def parse(
    value: DateTimeLike,
    formats: str | Sequence[str] | None = None,
) -> dt.datetime:
    """Return a datetime.datetime parsed from a datetime, date, time, or string."""
    try:
        return tt.core.parse(value, formats)
    except ValueError:
        if not isinstance(value, str):
            raise
        return parser.parse(value, default=dt.datetime(1900, 1, 1, 0, 0, 0, 0))


def offset(reference: DateTimeLike, value: int | float, unit: str) -> dt.datetime:
    """Return a datetime offset by finite integer or float units from reference."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(
            f"unsupported type {type(value).__name__!r}; expected int or float"
        )
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("offset value must be finite")

    query = "SELECT ? + CAST(? AS INTERVAL)"
    interval = f"{value} {unit.strip().upper()}"
    parameters = (parse(reference), interval)
    row = duckdb.execute(query, parameters).fetchone()
    if row is None:
        raise RuntimeError("DuckDB offset query returned no result")
    return row[0]
