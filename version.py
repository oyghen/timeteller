#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "purekit",
#   "typer",
# ]
# ///

import re
import subprocess
import tomllib
from enum import StrEnum, auto
from pathlib import Path
from typing import Annotated, Any

import purekit as pk  # type: ignore
import typer  # type: ignore

LIB_NAME = "timeteller"
CLI_NAME = "timeteller-cli"

ROOT = Path(__file__).resolve().parent
ROOT_PYPROJECT = ROOT / "pyproject.toml"
LIB_PYPROJECT = ROOT / "packages" / LIB_NAME / "pyproject.toml"
CLI_PYPROJECT = ROOT / "packages" / CLI_NAME / "pyproject.toml"


class BumpType(StrEnum):
    """Supported version bump types."""

    major = auto()
    minor = auto()
    patch = auto()
    stable = auto()
    alpha = auto()
    beta = auto()
    rc = auto()
    post = auto()
    dev = auto()


def main(
    bump_types: Annotated[
        list[BumpType], typer.Option("--bump", help="Specify bump type.")
    ],
) -> None:
    """Bump versions for lockstep release.

    Example:
    $ uv run version.py --bump minor
    $ uv run version.py --bump minor --bump rc
    $ uv run version.py --bump rc
    $ uv run version.py --bump stable
    """
    ensure_clean_worktree()
    bumped_version = preview_versions(bump_types)
    ensure_tag_available(bumped_version)
    bump_versions(bump_types)
    version = project_version(ROOT_PYPROJECT)
    check_versions(version)
    update_dependency_pin(version)
    refresh_lockfile()
    commit_bump(version)
    tag_commit(version)
    typer.echo(pk.text.headline(typer.style("if successful", fg=typer.colors.YELLOW)))
    typer.echo(f"git push --no-follow-tags origin HEAD && git push origin v{version}")


def ensure_clean_worktree() -> None:
    """Prevent release automation from including unrelated changes."""
    result = run(
        "git",
        "status",
        "--porcelain",
        "--untracked-files=all",
        capture_output=True,
    )
    if result.stdout.strip():
        raise RuntimeError("Version bumps require a clean Git working tree")


def ensure_tag_available(version: str) -> None:
    """Fail if the release tag already exists locally or on origin."""
    tag = f"v{version}"
    local_ref = f"refs/tags/{tag}"
    local_result = run(
        "git",
        "show-ref",
        "--exists",
        local_ref,
        check=False,
        capture_output=True,
    )

    if local_result.returncode == 0:
        raise RuntimeError(f"Release tag {tag} already exists locally")
    if local_result.returncode != 2:
        raise RuntimeError(
            f"Could not check local release tag {tag}: "
            f"git show-ref --exists exited with status {local_result.returncode}"
            f"; stderr={local_result.stderr.strip()!r}"
        )

    remote_result = run(
        "git",
        "ls-remote",
        "--exit-code",
        "--tags",
        "origin",
        local_ref,
        check=False,
        capture_output=True,
    )
    if remote_result.returncode == 0:
        remote_refs = {
            line.partition("\t")[2] for line in remote_result.stdout.splitlines()
        }
        if local_ref in remote_refs:
            raise RuntimeError(f"Release tag {tag} already exists on origin")
        raise RuntimeError(
            f"Could not verify remote release tag {tag}: "
            "git ls-remote returned an unexpected ref"
        )
    if remote_result.returncode != 2:
        raise RuntimeError(
            f"Could not check remote release tag {tag} on origin: "
            f"git ls-remote exited with status {remote_result.returncode}"
        )


def bump_versions(bumps: list[BumpType]) -> None:
    """Bump the workspace root and package versions in one uv-style sequence."""
    run(*uv_version_args(bumps))
    run(*uv_version_args(bumps, package=LIB_NAME))
    run(*uv_version_args(bumps, package=CLI_NAME))


def preview_versions(bumps: list[BumpType]) -> str:
    """Preview all workspace versions and ensure they agree before any mutation."""
    versions: list[str] = []
    for package in (None, LIB_NAME, CLI_NAME):
        result = run(
            *uv_version_args(bumps, package=package, dry_run=True, short=True),
            capture_output=True,
        )
        version = result.stdout.strip()
        if not version:
            target = package or "workspace root"
            raise RuntimeError(f"uv did not preview a version for {target}")
        versions.append(version)

    if len(set(versions)) != 1:
        raise RuntimeError(
            "Version preview mismatch: "
            f"root={versions[0]}, lib={versions[1]}, cli={versions[2]}"
        )

    return versions[0]


def uv_version_args(
    bumps: list[BumpType],
    package: str | None = None,
    *,
    dry_run: bool = False,
    short: bool = False,
) -> list[str]:
    """Build a uv version command that preserves bump order."""
    args = ["uv", "version"]
    if dry_run:
        args.append("--dry-run")
    if short:
        args.append("--short")
    args.append("--frozen")

    for bump in bumps:
        args.extend(["--bump", bump.value])

    if package is not None:
        args.extend(["--package", package])

    return args


def project_version(path: Path) -> str:
    """Return the project version from a pyproject.toml file."""
    data: dict[str, Any] = tomllib.loads(path.read_text(encoding="utf-8"))
    version = data["project"]["version"]
    if not isinstance(version, str):
        raise TypeError(f"Project version in {path} must be a string")
    return version


def check_versions(version: str) -> None:
    """Verify that package versions match the workspace version."""
    lib_version = project_version(LIB_PYPROJECT)
    cli_version = project_version(CLI_PYPROJECT)

    if lib_version != version or cli_version != version:
        raise RuntimeError(
            f"Version mismatch: root={version}, lib={lib_version}, cli={cli_version}"
        )


def update_dependency_pin(version: str) -> None:
    """Update the CLI package's exact dependency pin on the library."""
    cli_text = CLI_PYPROJECT.read_text(encoding="utf-8")
    updated = replace_exact_pin(cli_text, LIB_NAME, version)

    if updated != cli_text:
        CLI_PYPROJECT.write_text(updated, encoding="utf-8")


def replace_exact_pin(text: str, package: str, version: str) -> str:
    """Replace an exact dependency pin with a new version."""
    pattern = rf"({re.escape(package)}\[plus\]==)([^\s,;\"']+)"
    updated, count = re.subn(pattern, rf"\g<1>{version}", text, count=1)

    if count != 1:
        raise RuntimeError(f"Could not find exact pin for {package} in {CLI_PYPROJECT}")

    return updated


def refresh_lockfile() -> None:
    """Regenerate the uv lockfile."""
    run("uv", "lock")


def commit_bump(version: str) -> None:
    """Stage changed files and commit the version bump."""
    prefix = typer.style("Created commit", fg=typer.colors.GREEN, bold=True)
    message = (
        f"chore(release): bump version to v{version}\n\n"
        "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
    )

    # Stage only the files this script mutates
    files = (ROOT_PYPROJECT, LIB_PYPROJECT, CLI_PYPROJECT, "uv.lock")
    for file_name in files:
        run("git", "add", str(file_name))

    run("git", "commit", "-m", message)

    typer.echo(f"{prefix} {message}")


def tag_commit(version: str) -> None:
    """Create an annotated release tag for the version."""
    prefix = typer.style("Created tag", fg=typer.colors.GREEN, bold=True)
    tag = f"v{version}"

    run("git", "tag", "-a", tag, "-m", tag)

    typer.echo(f"{prefix} {tag}")


def run(
    *args: str,
    check: bool = True,
    capture_output: bool = False,
) -> subprocess.CompletedProcess[str]:
    """Run a command in the repository root."""
    return subprocess.run(
        args,
        check=check,
        capture_output=capture_output,
        text=True,
        cwd=ROOT,
    )


if __name__ == "__main__":
    typer.run(main)
