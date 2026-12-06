# Contributing to rayforce-py

Thank you for helping. This page says how to build and test the bindings and what a pull
request needs before it merges. Questions are welcome on the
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

## Before you open a pull request

```sh
make lint    # ruff, mypy and clang-format; this one rewrites files
make test    # the test suite
```

CI runs the suite with coverage on every pull request, and a pull request merges only
when it passes.

## What a pull request needs

- **One purpose.** A fix, a feature, or a core bump, not several. Small pull requests are
  reviewed sooner.
- **A test** for a change in behaviour. A bug fix comes with the test that fails without it.
- **A changelog entry** under `## Unreleased` at the top of
  [`docs/docs/content/CHANGELOG.md`](docs/docs/content/CHANGELOG.md), in the
  `New Features`, `Improvements` or `Bug Fixes` group. Add the heading if a release has
  just taken it. Follow the entries already there: a bold first sentence that says what
  changed for the user, then the detail. Say plainly when a change breaks existing code.
  A pull request that changes nothing a user can see (CI, docs, repository upkeep) gets
  the `skip-changelog` label instead; ask a maintainer to add it.
- **Commit messages** in the style of the history: `type(scope): summary`, with the types
  `feat`, `fix`, `docs`, `test`, `build`, `ci`, `chore`. This is a convention, not a check.

## Review and merge

Every pull request needs an approval from a [code owner](.github/CODEOWNERS) and green CI.
Pull requests are squash-merged, so the pull request's title becomes the commit: write it
as you would a commit message.

## Conduct

Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md).
