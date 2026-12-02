import datetime as dt
from importlib import metadata
from types import ModuleType

import pytest
import timeteller
import timeteller_cli.cli as cli
from timeteller_cli.cli import app
from typer.testing import CliRunner


def test_project_name(project_name: str, project_pkg: ModuleType):
    assert project_pkg.__name__ == project_name


def test_project_version(project_name: str, project_pkg: ModuleType):
    assert project_pkg.__version__ == metadata.version(project_name)


def test_lib_name():
    assert timeteller.__name__ == "timeteller"


def test_version_command_prints_library_name_and_version():
    result = CliRunner().invoke(app, ["--version"])

    assert result.exit_code == 0
    assert result.stdout.strip() == f"{timeteller.__name__} {timeteller.__version__}"


def test_no_command_prints_help():
    result = CliRunner().invoke(app)

    assert result.exit_code == 2
    assert "Usage:" in result.stdout
    assert "Commands" in result.stdout


@pytest.mark.parametrize(
    "operation, expected",
    [
        ("add", "2024-01-01T17:30:00"),
        ("sub", "2024-01-01T06:30:00"),
    ],
)
def test_offset_accepts_fractional_hours(operation: str, expected: str):
    result = CliRunner().invoke(
        app,
        ["offset", "2024-01-01T12:00:00", operation, "5.5", "hours"],
    )

    assert result.exit_code == 0
    assert expected in result.stdout


def test_offset_preserves_integer_values():
    result = CliRunner().invoke(
        app,
        ["offset", "2024-01-01T12:00:00", "add", "2", "hours"],
    )

    assert result.exit_code == 0
    assert "2024-01-01T14:00:00" in result.stdout


@pytest.mark.parametrize(
    "value, expected_message",
    [
        ("invalid", "Invalid value for"),
        ("nan", "Offset value must be finite"),
    ],
)
def test_offset_rejects_invalid_values(value: str, expected_message: str):
    result = CliRunner().invoke(
        app,
        ["offset", "2024-01-01T12:00:00", "add", value, "hours"],
    )

    assert result.exit_code == 2
    assert expected_message in result.output


def test_datesub_command_accepts_valid_unit():
    result = CliRunner().invoke(
        app,
        ["datesub", "2024-01-01", "2024-01-03", "--unit", "days"],
    )
    assert result.exit_code == 0
    assert "2" in result.stdout


def test_datesub_command_rejects_injection_unit():
    result = CliRunner().invoke(
        app,
        ["datesub", "2024-01-01", "2024-01-03", "--unit", "days'; SELECT 1"],
    )
    assert result.exit_code == 2
    assert "invalid choice" in result.output


def test_duration_command_with_explicit_midnight_datetime():
    result = CliRunner().invoke(
        app,
        ["duration", "2024-01-01T00:00:00", "2024-01-01T12:00:00"],
    )
    assert result.exit_code == 0
    assert "12h" in result.stdout


def test_parse_cli_datetime_preserves_midnight_type_intent():
    parsed, is_date_fmt = cli.parse_cli_datetime("2024-01-01T00:00:00")
    assert parsed.hour == 0
    assert is_date_fmt is False


def test_parse_cli_date_uses_date_intent():
    parsed, is_date_fmt = cli.parse_cli_datetime("2024-01-01")
    assert parsed == dt.datetime(2024, 1, 1)
    assert is_date_fmt is True
