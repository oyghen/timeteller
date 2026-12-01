<div align="center">

# timeteller

[![GitHub](https://img.shields.io/badge/github-code-blue?label=GitHub)](https://github.com/oyghen/timeteller/tree/main/packages/timeteller)
[![PyPI](https://img.shields.io/pypi/v/timeteller?label=PyPI)](https://pypi.org/project/timeteller)
[![License](https://img.shields.io/badge/License-BSD%203--Clause-blue.svg)](https://github.com/oyghen/timeteller/blob/main/LICENSE)
[![CI](https://github.com/oyghen/timeteller/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/oyghen/timeteller/actions/workflows/ci.yml)

</div>

`timeteller` is a Python library for parsing, formatting, and working with
dates and times. Its core module uses only the Python standard library. The
optional `plus` module adds flexible parsing, calendar-aware arithmetic,
duration summaries, and stopwatches.

## Installation

Install the core library (stdlib-only, no extra dependencies):

```bash
pip install timeteller
```

Install with extended functionality:

```bash
pip install 'timeteller[plus]'
```

Requires Python 3.11 or newer. The `plus` extra installs the additional
dependencies it needs.

## Usage

The core module provides standard-library date/time parsing and utilities:

```python
import timeteller as tt

moment = tt.core.parse("2024-01-01T12:30:00")
tomorrow = tt.core.offset("2024-01-01", 1, "days")

print(tt.core.isoformat(moment))  # 2024-01-01T12:30:00
print(tt.core.isoformat(tomorrow))  # 2024-01-02
```

Install the `plus` extra to use flexible parsing, duration calculations,
calendar-aware arithmetic, or a stopwatch:

```python
import timeteller as tt

duration = tt.plus.Duration("2024-01-01", "2024-02-02")
print(duration)  # 1mo 1d

months = tt.plus.datesub("months", "2024-01-01", "2024-02-01")
print(months)  # 1

later = tt.plus.offset("2024-01-01T12:00:00", 5.5, "hours")
print(tt.core.isoformat(later))  # 2024-01-01T17:30:00

with tt.plus.Stopwatch("work") as stopwatch:
    pass
print(stopwatch.duration)
```

`Duration` orders its inputs and reports the non-negative elapsed time.
`datesub` returns the number of complete time units between two values.
`offset` supports integer or fractional units accepted by DuckDB. `Stopwatch`
can be used as a context manager or decorator and logs the elapsed time.

The core module also provides `now`, `timestamp`, `last_day`, `count`, and
`range`; see their docstrings for details.

## License

The `timeteller` library is licensed under BSD 3-Clause. See the
[license file](../../LICENSE).
