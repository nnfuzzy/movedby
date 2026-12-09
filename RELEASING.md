# Releasing movedby

movedby was developed inside a private monorepo, in the folder `movedby/`. The public
repository starts as that folder's files in one fresh commit, and from then on it is
where movedby is developed; PyPI is fed from it. Nothing here runs by itself: every
step below is a person's decision.

## Before the first release

Decide, once:

- **The name of the owner.** `pyproject.toml` and `LICENSE` say `nnfuzzy`, and the
  project links point at `github.com/nnfuzzy/movedby`. If the package should live under
  an organisation or carry another author name, change those three places first.
- **The tutorial's data.** No price series ships: `tutorial/data/nvidia-2026-11-25.json`
  holds the one sentence about the price that the judges were sent, with its source
  named (Twelve Data), because a vendor's series is not ours to pass on. The news items
  are written in our own words. `tutorial/nvidia.ledger.jsonl` and `tests/golden/` hold
  answers of Jev and OpenAI Decisions to our own requests; the two providers' terms on
  publishing outputs have not been read.
- **The lint rules.** `[tool.ruff]` is not in `pyproject.toml` yet. The intended rules
  are `select = ["E","F","W","I","B","UP","SIM","RUF","C4","PT","RET","TID"]` and
  `line-length = 110`; the code is clean under them. Add the block, then add
  `uv run ruff check .` to `.github/workflows/ci.yml`.

## The public repository, once

The first public commit holds the folder's files and none of the private history: the
private commits name their author in full and other private projects in their messages,
and a public repository shows both to everyone. The author of the public commit is the
identity the owner chose for the public repository. From the monorepo's root, with
`movedby/` on its main branch:

```bash
git subtree split --prefix movedby -b movedby-split
```

Then one commit with that branch's files, under the chosen name and address. An address
in a public commit can be read and collected by anyone; GitHub's noreply address
(`<id>+<login>@users.noreply.github.com`) avoids that, the account's own address does not:

```bash
GIT_AUTHOR_NAME=<name> GIT_AUTHOR_EMAIL=<address> GIT_COMMITTER_NAME=<name> GIT_COMMITTER_EMAIL=<address> git commit-tree 'movedby-split^{tree}' -m "movedby 0.1.0: what moved the decision"
```

Point a branch `movedby-public` at the commit it prints. Create an empty public
repository `movedby` on GitHub (no README, no licence), then:

```bash
git push git@github.com:nnfuzzy/movedby.git movedby-public:main
```

After that push the public repository is movedby's home: changes are made and released
there, under the same identity. The folder in the monorepo
is a copy of a release, refreshed by copying the files in; it is not pushed again.

In the public repository's settings, create two environments, `testpypi` and `pypi`.
Give `pypi` a required reviewer, so that a tag cannot publish without a click.

## PyPI, once

The name `movedby` was free on PyPI and TestPyPI on 2026-11-29. On both sites, under
"Publishing", add a pending trusted publisher:

| field | value |
|---|---|
| PyPI project name | `movedby` |
| owner | `nnfuzzy` |
| repository | `movedby` |
| workflow | `release.yml` |
| environment | `pypi` (on TestPyPI: `testpypi`) |

No API token is created or stored: GitHub proves to PyPI which workflow is asking.

## A release

1. Set the version in `pyproject.toml`, give the section in `CHANGELOG.md` its date,
   and run `uv lock`. If a chart or the window changed, draw the README's pictures again
   (`tools/readme_figure.py`, `tools/desk_picture.py`, `tools/play_picture.py`; the commands are in
   `docs/development.md`). If `movedby demo` prints something new, the README's block under "movedby for the
   impatient" changes with it: `tests/test_readme.py` says so. The README is the page on PyPI and cannot be changed for a version.
2. `uv run pytest && uv run mypy src/movedby`, and once with a key,
   `uv run pytest -m live` (paid: under 0.3 US cents for Jev and Decisions, 16 calls on
   Kairos).
3. Push to the public repository's main branch. CI must be green there.
4. Rehearse: in the public repository, run the workflow "Release" by hand with the
   target `testpypi`. Then, in a fresh environment, fetch exactly that version from
   TestPyPI without its dependencies and install the fetched file, so that the
   dependencies come from PyPI and no other `movedby` can be picked:
   ```bash
   VERSION=$(uv version --short)
   pip download --no-deps --index-url https://test.pypi.org/simple/ --dest rehearsal "movedby==$VERSION"
   pip install rehearsal/movedby-$VERSION-py3-none-any.whl
   python tests/first_run.py
   ```
5. Tag the public repository's main branch `v<version>` and push the tag. The workflow
   checks that the tag is the version, runs the tests, builds, and publishes to PyPI
   after the environment's reviewer approves.

A version on PyPI cannot be replaced. A mistake is fixed by the next version; a release
that must not be installed can be yanked on PyPI.
