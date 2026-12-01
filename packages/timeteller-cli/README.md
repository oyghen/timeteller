<div align="center">

# timeteller-cli

[![GitHub](https://img.shields.io/badge/github-code-blue?label=GitHub)](https://github.com/oyghen/timeteller/tree/main/packages/timeteller-cli)
[![PyPI](https://img.shields.io/pypi/v/timeteller-cli?label=PyPI)](https://pypi.org/project/timeteller-cli)
[![License](https://img.shields.io/badge/License-BSD%203--Clause-blue.svg)](https://github.com/oyghen/timeteller/blob/main/LICENSE)
[![CI](https://github.com/oyghen/timeteller/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/oyghen/timeteller/actions/workflows/ci.yml)

</div>

Command-line interface for the
[`timeteller`](https://pypi.org/project/timeteller/) date and time library.

## Installation

Install as a command-line tool with [uv](https://docs.astral.sh/uv/):

```console
uv tool install timeteller-cli
```

Or install into the active Python environment:

```console
python -m pip install timeteller-cli
```

Requires Python 3.11 or newer. The library and its `plus` extra are installed
automatically.

## Usage

Show a duration summary between two dates or times:

```console
timeteller duration 2024-01-01 2024-01-03
```

Calculate the difference in complete time units:

```console
timeteller datesub 2024-01-01 2024-02-01 --unit months
```

Add or subtract time units from a date/time. Fractional values are supported:

```console
timeteller offset 2024-01-01T12:00:00 add 5.5 hours
```

The example offsets the input by 5 hours and 30 minutes. For `duration` and
`datesub`, the end value is optional; when omitted, it defaults to today for a
date input or now for a date/time input. These commands accept `YYYY-MM-DD` or
`YYYY-MM-DDTHH:MM:SS` values. `offset` also accepts `today` and `now`.

See all options with:

```console
timeteller --help
```

## License

The CLI code is licensed under BSD 3-Clause. See the
[license file](../../LICENSE).
