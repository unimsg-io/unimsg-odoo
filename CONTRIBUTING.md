# Contributing to OdooPro

Welcome to the OdooPro project! This guide describes how we work: branches, commits, versions,
merge requests and code standards. Every repo in the `modules` group carries the same copy.

## Table of Contents

- [Getting Started](#getting-started)
- [Branches](#branches)
- [Commit Messages](#commit-messages)
- [Versions and Changelogs](#versions-and-changelogs)
- [Merge Requests](#merge-requests)
- [Code Standards](#code-standards)
- [Testing](#testing)
- [Starting a New Odoo Series](#starting-a-new-odoo-series)
- [Issue Reporting](#issue-reporting)

## Getting Started

### Prerequisites

- Python 3.12+ installed and read [anthonywritescode](https://github.com/anthonywritescode/explains) chapters
- Git configured with your name and email
- An [OWTI GITLAB](https://git.owti.ir) account with SSH keys set up
- Development environment properly configured (**odoo base dev** repository)
- `pre-commit` installed and enabled in every repo you work on:
  ```bash
  pip install pre-commit
  pre-commit install --install-hooks
  ```
  This installs the code checks **and the commit-message check**. A commit whose title is
  not in the conventional format is refused on your machine.
- Run the hooks on your changes without committing:
  ```bash
  pre-commit run
  ```

### Setting Up Your Development Environment

1. **Fork the `odoo base dev` repository** on Gitlab and follow its instructions

## Branches

Each repo has one long-lived branch per Odoo series: `17.0`, `18.0`, `20.0`. They are
protected and they are what gets released. There is no `develop` or `main` branch.

Work happens on a short-lived branch that starts from the series it targets and comes back
into it through a merge request. Name it `<type>/<series>/<slug>`:

| Type | Use it for |
|------|-----------|
| `feature/<series>/<slug>` | new functionality |
| `fix/<series>/<slug>` | a bug fix that can wait for the next merge |
| `hotfix/<series>/<slug>` | a fix that must reach customers now |
| `dev/<series>/<slug>` | large, long-running work such as a series migration |

Examples: `feature/18/button-model`, `hotfix/18/add-studio-bridge`, `dev/20/migration-to-20`.

Rules:

- Branch from the series you target and keep your branch rebased on it.
- One topic per branch. The branch is deleted when its merge request is merged.
- A fix needed on two series is two branches and two merge requests. Nothing is ported
  automatically.
- Only Maintainers merge into a series branch. Intermediate branches (for example a
  `dev/<series>/…` integration branch) may be merged by developers.

### Working on a change

```bash
git checkout 18.0
git pull
git checkout -b fix/18/short-description
# ... make your changes, commit with conventional messages ...
git push -u origin fix/18/short-description
# open a merge request targeting 18.0
```

## Commit Messages

We use **Conventional Commits**. This is not only style: the release job reads the commit
titles merged into a series branch and computes versions and changelogs from them.

### Format

```
<type>[optional scope]: <description>

[optional body]

[optional footer(s)]
```

### Types and what they release

| Type | Meaning | Release |
|------|---------|---------|
| `fix` | bug fix for the user | patch |
| `feat` | new feature for the user | minor |
| `feat!` / `fix!` or a `BREAKING CHANGE:` footer | incompatible change | major |
| `perf` | performance improvement | patch |
| `refactor` | code change with no feature and no fix | none |
| `docs`, `style`, `test`, `build`, `ci`, `chore` | as their names say | none |

A merge whose commits are all `refactor:`/`docs:`/`chore:` ships **no** version, even if it
changed code customers run. If it must ship, one of its commits has to say `fix:` or `feat:`.

`chore(release): …` is reserved for the release bot.

### Rules

1. **Type and description are mandatory**
2. **Use lowercase** for type and description
3. **Keep description under 72 characters**
4. **Use imperative mood** ("add feature" not "added feature")
5. **Scope is the module directory name** (`fix(op_calendar_map): …`); the changelog groups by it
6. **Use body** for detailed explanations when necessary
7. **Reference issues** in footer when applicable

### Examples

```
feat(op_calendar_map): add a warning when no location is set
```

```
fix(queue_job): retry a job whose worker died

Closes OdooPro-1234
```

```
feat(op_base)!: drop the legacy license endpoint

BREAKING CHANGE: instances still calling /license/v1 must upgrade op_base first
```

## Versions and Changelogs

Every module directory has its own `version` in `__manifest__.py`, in the form
`<series>.X.Y.Z` (for example `18.0.1.4.2`). Odoo instances update a module when that string
changes, so every shipped change must move it.

What happens when a merge request is merged into a series branch:

1. The release job computes the repo's next release from the commit titles since the last
   tag and tags the repo (`18.0.1.0.1`). The tag is the repo's counter, not a module's version.
2. For every module directory that changed since the last tag:
   - if you changed its manifest version in the merge request, it is **trusted and left alone**;
   - otherwise the job bumps the module's own version: patch, minor or major according to the
     commits that touched it.
3. A root `CHANGELOG.md` is generated from the commit titles and committed together with the
   manifests as `chore(release): … [skip ci]`.

Your side of the deal:

- **You may bump by hand.** If you do, bump the module you changed, in the same merge request,
  to a version **higher than the one on the target branch**. The merge request pipeline
  (`version-check`) refuses a lower or equal version and names the module.
- **You may leave it.** The job bumps it after the merge.
- **Write the module's changelog by hand**, in `<module>/CHANGELOG.md`, in the same merge
  request as the change. That file is the team's record for the module.
- **Never edit the root `CHANGELOG.md`.** It is generated and overwritten on every release.

The first release of a repo (and of each new series branch) only tags a baseline and touches
no manifest; the rules above apply from the second release on.

## Merge Requests

### Before submitting

1. Rebase your branch on the target series branch
2. Make sure `pre-commit run --all-files` is clean
3. Run the tests of the modules you touched
4. Update the module's `CHANGELOG.md` and, if you want, its manifest version
5. Update documentation if needed

### Merge request content

- **Title** in conventional commit format
- **Description** of the change and why
- **Link to related issues**
- **Screenshots** for UI changes
- **Testing instructions** for reviewers

### Review and merge

1. The merge request pipeline runs `version-check`; read its result
2. At least one code review from a maintainer
3. All conversations resolved before merging
4. **Merge with a merge commit. Do not squash.** The release job reads every commit title
   for its type and scope; squashing collapses them into one title and loses the other
   modules' bumps.

## Code Standards

### Python Code Style

- Follow **PEP 8** guidelines
- **ruff** formats and lints the code; it runs from pre-commit, do not run other formatters
- Maximum line length: **88 characters**
- Odoo module checks come from the **OCA pre-commit hooks**, also run by pre-commit

### Documentation Standards

- All public functions must have **docstrings**
- Use **Google-style docstrings**
- Include **type hints** for all function parameters and returns
- Update relevant documentation when adding features

### Example Function Documentation

```python
def calculate_discount(price: float, discount_rate: float) -> float:
    """Calculate the discounted price for a given item.
    Args:
        price: The original price of the item
        discount_rate: The discount rate as a decimal (0.1 for 10%)

    Returns:
        The discounted price rounded to 2 decimal places

    Raises:
        ValueError: If price is negative or discount_rate is not between 0 and 1
    Example:
        >>> calculate_discount(100.0, 0.15)
        85.0
    """
    if price < 0:
        raise ValueError("Price cannot be negative")
    if not 0 <= discount_rate <= 1:
        raise ValueError("Discount rate must be between 0 and 1")

    return round(price * (1 - discount_rate), 2)
```

## Testing

- All new features must include tests; bug fixes must include a regression test
- Tests live in the module's `tests/` directory and run with Odoo's test runner:
  ```bash
  odoo -d <db> -i <module> --test-enable --stop-after-init
  ```
- Name tests by behaviour:
  ```python
  def test_should_calculate_discount_correctly(self):
      ...

  def test_should_raise_error_when_price_is_negative(self):
      ...
  ```

## Starting a New Odoo Series

1. A Maintainer creates `<N>.0` from the tip of the previous series.
2. Migration work goes in `dev/<N>/migration-to-<N>`; move every manifest version to
   `<N>.0.x` in that branch.
3. The first push to the new branch cuts its baseline tag. From then on it releases like any
   other series.

## Issue Reporting

### Bug Reports

Include the following information:

- **Environment details** (OS, Python version, OdooPro version)
- **Steps to reproduce** the issue
- **Expected vs actual behavior**
- **Error messages** and stack traces
- **Minimal code example** if applicable

### Feature Requests

Include the following information:

- **Clear description** of the proposed feature
- **Use case** and business justification
- **Proposed implementation** approach
- **Potential breaking changes** or considerations

### Issue Labels

We use labels to categorize issues:

- `bug` - Something isn't working
- `enhancement` - New feature or improvement
- `documentation` - Documentation needs update
- `good first issue` - Good for newcomers
- `help wanted` - Extra attention needed
- `priority:high` - High priority issues

Thank you for contributing to OdooPro! Your efforts help make this project better for everyone.
