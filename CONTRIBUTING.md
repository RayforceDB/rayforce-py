# Contributing to rayforce-py

Thank you for helping. This page says how to build and test the bindings and what a pull
request needs before it merges, and how a release is made. Questions are welcome on the
[RayforceDB Zulip](https://rayforcedb.zulipchat.com); a vulnerability goes through
[SECURITY.md](SECURITY.md), not a public issue.

## Setup

You need Python 3.11 or later, a C toolchain (`make`, `clang`) and `git`. Linux x86-64 and
macOS arm64 are the supported platforms.

```sh
git clone https://github.com/RayforceDB/rayforce-py && cd rayforce-py
python3 -m venv .venv && . .venv/bin/activate
make app                              # clones the pinned core and rayforce-q, builds the extension
pip install -e ".[dev,test-plugins]"
```

`make app` fetches the RayforceDB core and rayforce-q at the versions pinned at the top of
the Makefile and builds `rayforce/_rayforce_c.so` and `rayforce/bin/rayforce` from them.
To build against your own checkout of the core, pass `RAYFORCE_LOCAL_PATH=/path/to/rayforce`.

## Branches

Pull requests go to `dev`, the default branch. `master` holds releases only: the one
pull request it takes is `dev` → `master`, and merging it publishes a version.

## Before you open a pull request

```sh
make lint    # ruff, mypy and clang-format; this one rewrites files
make check   # the same linters, changing nothing: what CI runs
make test    # the test suite
```

CI runs the linters, the suite with coverage on Linux, and the suite again on the oldest
supported Python and on macOS. A pull request merges only when the required ones pass.

## What a pull request needs

- **One purpose.** A fix, a feature, or a core bump, not several. Small pull requests are
  reviewed sooner.
- **A test** for a change in behaviour. A bug fix comes with the test that fails without it.
- **A changelog entry** under `## **Unreleased**` at the top of
  [`CHANGELOG.md`](CHANGELOG.md), in the
  `New Features`, `Improvements` or `Bug Fixes` group. Add the heading if a release has
  just taken it. Follow the entries already there: a bold first sentence that says what
  changed for the user, then the detail. Say plainly when a change breaks existing code.
  A pull request that changes nothing a user can see (CI, docs, repository upkeep) gets
  the `skip-changelog` label instead; ask a maintainer to add it.
- **Commit messages** in the style of the history: `type(scope): summary`, with the types
  `feat`, `fix`, `docs`, `test`, `build`, `ci`, `chore`. This is a convention, not a check.

## Review and merge

Every pull request needs an approval from a [code owner](.github/CODEOWNERS) and green CI.
Pull requests are squash-merged, so the pull request's title becomes the commit on
`dev`: write it as you would a commit message. Nobody pushes to `dev` or `master` directly.

## Releases

Maintainers release, with two pull requests:

```sh
make release VERSION=X.Y.Z   # opens "release: X.Y.Z" into dev
make ship                    # after it is merged: opens the dev -> master pull request "X.Y.Z"
```

`make release` bumps the version in `pyproject.toml`, `setup.py` and
`rayforce/__init__.py` and turns the changelog's `## **Unreleased**` heading into the
version's. The `dev` → `master` pull request is checked for its title, the version and the
changelog section, its wheels are built and tested, and it is merged with a **merge
commit**, never a squash: the merge commit's second parent is `dev`'s head, so the next
release shows only what is new.

The merge starts `.github/workflows/build-wheels.yml`, which builds and tests the wheels
again, publishes them to PyPI, and creates the tag and the GitHub Release from the
changelog section. Nobody pushes a tag. A published version cannot be replaced.

Versions follow [PEP 440](https://peps.python.org/pep-0440/): `X.Y.Z`, with `aN`, `bN` or
`rcN` for a pre-release.

## Conduct

Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md).
