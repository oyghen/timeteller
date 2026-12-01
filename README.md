# TimeTeller

TimeTeller is a Python workspace with two separately published packages:

- [`timeteller`](packages/timeteller/README.md): a date and time library with
  dependency-free core utilities and optional extended functionality.
- [`timeteller-cli`](packages/timeteller-cli/README.md): a command-line
  interface for calculating durations, date differences, and date offsets.

Both packages support Python 3.11 and newer. See the package READMEs for
installation instructions and usage examples.

## Development

Install the workspace packages and development tools with
[uv](https://docs.astral.sh/uv/):

```console
uv sync --dev --locked --all-packages --all-extras
```

Run the test suite, including doctests:

```console
uv run --no-sync pytest --verbose --doctest-modules --ignore=user --ignore=version.py
```

Run lint and formatting checks:

```console
uv run --no-sync ruff check
uv run --no-sync ruff format --check --diff
```

Or run the configured pre-commit hooks:

```console
uv run --no-sync pre-commit run --all-files
```

## Releases

Prepare a lockstep release of both packages with:

```console
uv run version.py --bump patch
```

The release preflight requires Git 2.43 or newer. The version script also
requires a clean working tree. It updates the workspace and package versions,
refreshes the lockfile, commits the release changes, and creates a
`v<version>` tag. Push the commit and tag with:

```console
git push --no-follow-tags origin HEAD && git push origin v1.2.3
```

The first command pushes the current branch to `origin` without following any
tags. Replace `v1.2.3` with the version printed by the script; the second
command pushes only that release tag to `origin`. Pushing it triggers the
release workflow, which builds and publishes both packages to PyPI.

## License

The library and CLI code are licensed under BSD 3-Clause. See the [license
file](LICENSE).
