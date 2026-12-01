import importlib.util
import sys
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest


@pytest.fixture
def release_script(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """Load the release script without its standalone-only purekit dependency."""
    monkeypatch.setitem(sys.modules, "purekit", ModuleType("purekit"))
    module_name = "_timeteller_version_script"
    script_path = Path(__file__).parents[1] / "version.py"
    spec = importlib.util.spec_from_file_location(module_name, script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, module_name, module)
    spec.loader.exec_module(module)
    return module


def test_tag_check_rejects_existing_local_tag(
    release_script: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []

    def fake_run(args: Sequence[str], **kwargs: object) -> SimpleNamespace:
        calls.append(list(args))
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(release_script.subprocess, "run", fake_run)

    with pytest.raises(RuntimeError, match="already exists locally"):
        release_script.ensure_tag_available("1.2.3")

    assert calls == [["git", "show-ref", "--exists", "refs/tags/v1.2.3"]]


def test_tag_check_rejects_existing_origin_tag(
    release_script: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []

    def fake_run(args: Sequence[str], **kwargs: object) -> SimpleNamespace:
        calls.append(list(args))
        if args[1] == "show-ref":
            return SimpleNamespace(
                returncode=2,
                stdout="",
                stderr="reference does not exist",
            )
        return SimpleNamespace(
            returncode=0,
            stdout="abc123\trefs/tags/v1.2.3\n",
            stderr="",
        )

    monkeypatch.setattr(release_script.subprocess, "run", fake_run)

    with pytest.raises(RuntimeError, match="already exists on origin"):
        release_script.ensure_tag_available("1.2.3")

    assert calls[1] == [
        "git",
        "ls-remote",
        "--exit-code",
        "--tags",
        "origin",
        "refs/tags/v1.2.3",
    ]


def test_tag_check_accepts_tag_absent_locally_and_on_origin(
    release_script: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[list[str], dict[str, object]]] = []
    results = iter(
        [
            SimpleNamespace(
                returncode=2,
                stdout="",
                stderr="reference does not exist",
            ),
            SimpleNamespace(returncode=2, stdout="", stderr=""),
        ]
    )

    def fake_run(args: Sequence[str], **kwargs: object) -> SimpleNamespace:
        calls.append((list(args), kwargs))
        return next(results)

    monkeypatch.setattr(release_script.subprocess, "run", fake_run)

    release_script.ensure_tag_available("1.2.3")

    assert calls[0][1]["capture_output"] is True
    assert calls[0][1]["text"] is True


@pytest.mark.parametrize(
    ("local_status", "remote_status", "expected_error"),
    [
        (0, None, "already exists locally"),
        (1, None, "permission denied"),
        (2, 128, "Could not check remote release tag"),
        (2, 1, "Could not check remote release tag"),
        (128, None, "Could not check local release tag"),
    ],
)
def test_tag_check_fails_closed_on_lookup_errors(
    release_script: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    local_status: int,
    remote_status: int | None,
    expected_error: str,
) -> None:
    calls: list[list[str]] = []

    def fake_run(args: Sequence[str], **kwargs: object) -> SimpleNamespace:
        calls.append(list(args))
        status = local_status if args[1] == "show-ref" else remote_status
        stderr = "permission denied" if local_status == 1 else ""
        return SimpleNamespace(returncode=status, stdout="", stderr=stderr)

    monkeypatch.setattr(release_script.subprocess, "run", fake_run)

    with pytest.raises(RuntimeError, match=expected_error):
        release_script.ensure_tag_available("1.2.3")
    assert len(calls) == (2 if local_status == 2 else 1)


def test_tag_check_uses_configured_origin_and_exact_ref(
    release_script: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[list[str], dict[str, object]]] = []

    def fake_run(args: Sequence[str], **kwargs: object) -> SimpleNamespace:
        calls.append((list(args), kwargs))
        return SimpleNamespace(
            returncode=2,
            stdout="",
            stderr="",
        )

    monkeypatch.setattr(release_script.subprocess, "run", fake_run)

    release_script.ensure_tag_available("1.2.3")

    assert calls[1][0][-2:] == ["origin", "refs/tags/v1.2.3"]
    assert calls[1][1]["capture_output"] is True
    assert calls[1][1]["text"] is True


def test_preview_versions_uses_full_bump_sequence_for_all_projects(
    release_script: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[list[str], dict[str, object]]] = []

    def fake_run(args: Sequence[str], **kwargs: object) -> SimpleNamespace:
        calls.append((list(args), kwargs))
        return SimpleNamespace(stdout="1.3.0\n")

    monkeypatch.setattr(release_script.subprocess, "run", fake_run)
    bumps = [release_script.BumpType.minor, release_script.BumpType.rc]

    assert release_script.preview_versions(bumps) == "1.3.0"

    base = [
        "uv",
        "version",
        "--dry-run",
        "--short",
        "--frozen",
        "--bump",
        "minor",
        "--bump",
        "rc",
    ]
    assert [args for args, _ in calls] == [
        base,
        [*base, "--package", "timeteller"],
        [*base, "--package", "timeteller-cli"],
    ]
    assert all(
        kwargs["check"] is True
        and kwargs["capture_output"] is True
        and kwargs["text"] is True
        and kwargs["cwd"] == release_script.ROOT
        for _, kwargs in calls
    )


def test_preview_versions_rejects_disagreement(
    release_script: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    outputs = iter(["1.3.0\n", "1.3.0\n", "1.4.0\n"])

    def fake_run(*args: object, **kwargs: object) -> SimpleNamespace:
        return SimpleNamespace(stdout=next(outputs))

    monkeypatch.setattr(release_script.subprocess, "run", fake_run)

    with pytest.raises(RuntimeError, match="Version preview mismatch"):
        release_script.preview_versions([release_script.BumpType.minor])


def test_main_checks_tag_before_any_release_metadata_mutation(
    release_script: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    events: list[str] = []

    def record(name: str):
        def call(*args: object, **kwargs: object) -> str | None:
            events.append(name)
            return "1.2.3" if name in {"preview_versions", "project_version"} else None

        return call

    for name in (
        "ensure_clean_worktree",
        "preview_versions",
        "ensure_tag_available",
        "bump_versions",
        "project_version",
        "check_versions",
        "update_dependency_pin",
        "refresh_lockfile",
        "commit_bump",
        "tag_commit",
    ):
        monkeypatch.setattr(release_script, name, record(name))
    monkeypatch.setattr(release_script.typer, "echo", lambda *args: None)
    monkeypatch.setattr(
        release_script,
        "pk",
        SimpleNamespace(text=SimpleNamespace(headline=lambda text: text)),
    )

    release_script.main([release_script.BumpType.patch])

    assert events == [
        "ensure_clean_worktree",
        "preview_versions",
        "ensure_tag_available",
        "bump_versions",
        "project_version",
        "check_versions",
        "update_dependency_pin",
        "refresh_lockfile",
        "commit_bump",
        "tag_commit",
    ]


def test_main_does_not_mutate_release_metadata_when_tag_lookup_fails(
    release_script: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    mutations: list[str] = []

    monkeypatch.setattr(release_script, "ensure_clean_worktree", lambda: None)
    monkeypatch.setattr(release_script, "preview_versions", lambda bumps: "1.2.3")

    def reject_tag(version: str) -> None:
        raise RuntimeError("Could not check remote release tag")

    monkeypatch.setattr(release_script, "ensure_tag_available", reject_tag)
    for name in (
        "bump_versions",
        "update_dependency_pin",
        "refresh_lockfile",
    ):
        monkeypatch.setattr(
            release_script,
            name,
            lambda *args, _name=name: mutations.append(_name),
        )

    with pytest.raises(RuntimeError, match="Could not check remote release tag"):
        release_script.main([release_script.BumpType.patch])

    assert mutations == []
