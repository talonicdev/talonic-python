# Contributing

Thanks for helping improve the Talonic Python SDK. Bug reports, fixes and suggestions are welcome through [GitHub issues](https://github.com/talonicdev/talonic-python/issues) and pull requests. For security problems, follow [SECURITY.md](SECURITY.md) instead of opening an issue.

## Setup

You need Python 3.10 or newer and Node.js (CI uses version 22). Node is only used to fetch the API specification the models are generated from.

```bash
git clone https://github.com/talonicdev/talonic-python
cd talonic-python
python -m venv .venv && source .venv/bin/activate
npm ci
make install
```

`make install` installs the package in editable mode with its dev dependencies and sets up the pre-commit hook.

## Checks

```bash
make check
```

runs everything CI runs, in the same order:

| Step | Command | What it covers |
| --- | --- | --- |
| Format and lint | `make lint` | `ruff format --check` and `ruff check` |
| Types | `make typecheck` | `mypy --strict` on `src/talonic` |
| Spec drift | `make check-spec` | Regenerates the models and fails if they differ from the committed copy |
| Tests | `make test` | Unit, CLI and model tests; no network access |
| Build | `make build` | Source archive and wheel |

`make fmt` applies the formatter and the safe lint fixes.

CI runs the same sequence on Python 3.10 to 3.14, on Ubuntu and macOS.

### Live tests

```bash
TALONIC_API_KEY=tlnc_... make test-live
```

These run against the real API. They are read-only: nothing is uploaded, extracted or changed, so a run costs no credits. They are skipped unless you pass a key.

## How the code is organised

| Path | Contents |
| --- | --- |
| `src/talonic/client.py` | `Talonic` and `AsyncTalonic`, plus `extract()` and `search()` |
| `src/talonic/resources/` | One module per API area (documents, extractions, fields, jobs, schemas, credits, pricing, usage, webhooks), each with a sync and an async class |
| `src/talonic/_http.py` | Transport: headers, retries, error mapping |
| `src/talonic/errors.py` | The `TalonicError` hierarchy |
| `src/talonic/cli.py` | The `talonic` command |
| `src/talonic/_models/` | Pydantic models generated from the API specification. Do not edit by hand |
| `tests/` | `unit/`, `cli/`, `models/`, and the opt-in `live/` suite |
| `examples/` | Runnable scripts referenced from the README |

Every method exists twice, once on the sync class and once on the async class. A change to one needs the same change to the other, and a test for both.

## The API specification and generated models

The models in `src/talonic/_models/` are generated from the OpenAPI specification published in the [`@talonic/docs`](https://www.npmjs.com/package/@talonic/docs) npm package. `package.json` pins the version.

To move to a newer specification:

```bash
npm install @talonic/docs@latest
make models
git add package.json package-lock.json src/talonic/_models
```

Stage or commit the regenerated file before running `make check-spec`: the check compares a fresh generation with what is staged in git, so it reports drift while the file is still unstaged. A dependency update that bumps `@talonic/docs` without regenerating the models fails CI for the same reason.

## Pull requests

- Keep a change focused, and add or update tests with it.
- Run `make check` before pushing.
- Add a line under `## [Unreleased]` in [CHANGELOG.md](CHANGELOG.md) for anything a user of the package would notice.
- When behaviour visible in the README changes, update the README and the matching script in `examples/`.

## Releases

Releases are automated. A push to `main` that changes `src/`, `pyproject.toml` or `package.json` starts the publish workflow, which:

1. runs the same checks as CI,
2. builds the package,
3. bumps the patch version if the version in `src/talonic/_version.py` is already on PyPI, and commits that bump,
4. uploads to PyPI through Trusted Publishing (no stored tokens).

For a minor or major release, set the new version in `src/talonic/_version.py` in the same change; the workflow then publishes that version as is. Move the `Unreleased` notes in the changelog under the new version and date at the same time.

A version on PyPI can never be replaced, so nothing is uploaded unless every check passes.

## License

By contributing you agree that your contributions are licensed under the [MIT License](LICENSE).
