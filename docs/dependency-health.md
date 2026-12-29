# Dependency Health

**Status:** Proposed (2026-12-28)

## Summary

`sosig` will answer a second question: **how healthy are this project's dependencies?** Two
new commands read a manifest or lockfile, find each package's GitHub repository, and report
on it:

```bash
sosig deps resolve uv.lock   # print owner/name, one per line
sosig deps analyze uv.lock   # analyze each repository and report its health
```

The existing pipeline already accepts a list of repositories, so clone, metrics, scoring, and
storage are reused.

**`social_signal` can't be the health measure.** It rewards size and popularity, and an
abandoned project keeps both. This design adds a separate health status based on recent
maintenance, and leaves `social_signal` unchanged for comparing repositories.

## Goals

- Read dependency files from Python, TypeScript/JavaScript, Rust, and Go projects.
- Flag dependencies that look unmaintained, with the reason.
- Account for every dependency: analyzed, unresolved, or failed.
- Keep `sosig gh analyze` working as it does today.

## Non-goals

- **Vulnerability scanning.** `osv-scanner`, `pip-audit`, and `npm audit` already do this.
- **License or version-freshness checks.**
- **Comparing projects with each other.** See [Storage](#storage).
- **Hosts other than GitHub.** These dependencies are reported as unresolved.

## Why `social_signal` isn't enough

The npm package `request` is deprecated, and its last commit was in February 2020. Scored with
the current formula on 2026-12-28, it gets **80.1 out of 100**:

| Metric           | Value                        | Points | Maximum |
| ---------------- | ---------------------------- | ------ | ------- |
| Update frequency | 1.6 days between commits     | 23.7   | 25      |
| Age              | 16 years                     | 15.0   | 15      |
| Contributors     | 345                          | 15.0   | 15      |
| Stars            | 25,461                       | 15.0   | 15      |
| Commits          | 2,270                        | 10.0   | 10      |
| Open issues      | 122                          | 1.2    | 10      |
| Lines of code    | 14,926                       | 0.1    | 10      |

- `get_update_frequency` averages the gap between the first and last commit. It ignores the
  time since the last commit, so six silent years cost nothing.
- Age, contributors, stars, and commits rarely fall, so they can't show decline.
- More open issues *raise* the score.

Changing the weights wouldn't fix this, because no metric measures recent activity.

## Design

```
dependency file
  → parser      [Dependency(ecosystem, name, version, direct, dev)]
  → resolver    owner/name + deprecated flag, or unresolved
  → dedupe      one entry per repository
  → RepositoryService.analyze_repositories    (existing)
  → health      status + reasons
  → report
```

| Module                          | Responsibility                                   |
| ------------------------------- | ------------------------------------------------ |
| `src/sosig/deps/parsers.py`     | One function per file format, chosen by filename |
| `src/sosig/deps/resolver.py`    | Package to GitHub repository                     |
| `src/sosig/deps/health.py`      | Pure function from metrics to status and reasons |
| `src/sosig/commands/deps_cmds.py` | The `deps` command group                       |

Parsers and health rules do no network or database access, so they can be tested with fixture
files alone.

### Parsing

| File                                    | How direct dependencies are identified                    | Dev dependencies identified? |
| --------------------------------------- | --------------------------------------------------------- | ---------------------------- |
| `uv.lock`                               | Listed by the project's own (`editable`/`virtual`) entries | Yes                         |
| `requirements*.txt`, `requirements*.lock` | `# via` comments; without them, every entry is direct   | No                           |
| `package-lock.json` (v2, v3)            | The root entry, `packages[""]`                            | Yes                          |
| `Cargo.lock`                            | Listed by packages that have no `source`                  | No                           |
| `go.mod`                                | Lines without `// indirect`                               | No                           |

- For `# via` comments, an entry is direct if any name it cites isn't itself a package in the
  file. On this repo's `requirements.lock`, that rule gives exactly the four dependencies
  declared in `pyproject.toml`.
- **Direct, non-dev dependencies are the default.** You chose them and can replace them.
  `--all` adds transitive dependencies and `--dev` adds dev dependencies. Where a format can't
  identify dev dependencies, they are included.
- `yarn.lock`, `pnpm-lock.yaml`, and `package-lock.json` v1 are rejected with a clear error.
- `tomllib` needs Python 3.11. Add `tomli` for 3.10 rather than dropping that version.

### Resolving

The first rule that matches wins:

1. **Git source on GitHub:** use the URL in the file.
2. **Go module under `github.com/`:** use the first two path segments after the host.
3. **Known Go aliases:** `golang.org/x/<name>` is `golang/<name>`, `gopkg.in/<pkg>.vN` is
   `go-<pkg>/<pkg>`, and `gopkg.in/<user>/<pkg>.vN` is `<user>/<pkg>`.
4. **Everything else:** use the `SOURCE_REPO` project from the [deps.dev API][deps-dev].
5. **No match:** report the dependency as unresolved.

deps.dev covers all four ecosystems, so there is one client instead of one per registry. It
also returns `isDeprecated`, which GitHub doesn't know: `request` is deprecated on npm, but its
repository isn't archived.

In a spot check on 2026-12-28, deps.dev resolved all 13 packages in this repo's
`requirements.lock`, 4 of 4 npm and Cargo packages, and 3 of 5 Go modules. Rule 3 covers both
Go misses.

- **Dedupe on lowercase `owner/name`.** deps.dev lowercases names, GitHub ignores case, and
  monorepos publish many packages (`@babel/*`). The report lists every package behind a repo.
- **Links can be wrong.** They mostly come from publisher metadata, so the report shows the
  repository next to the package name.
- **Package names are sent to deps.dev.** Skip entries that the file marks as coming from a
  private registry or local path, and document this in the README.

### Health

Three metrics are added to `RepoMetrics` and `Repository`:

| Field                    | Source                                            |
| ------------------------ | ------------------------------------------------- |
| `last_commit_at`         | `git log -1 --format=%ct`                         |
| `contributors_last_year` | `git shortlog -sn --since='1 year ago' HEAD`      |
| `is_archived`            | `gh repo view --json isArchived`                  |

Don't use GitHub's `pushedAt` for recency. It reports 2024 for `request`, more than four years
after the last commit on its default branch.

The worst matching status applies, and every matching reason is shown:

| Status      | Rule                                                                           |
| ----------- | ------------------------------------------------------------------------------ |
| **At risk** | Deprecated, archived, or no commit for 2 years                                 |
| **Watch**   | No commit for 1 year, or at most one contributor in the last year              |
| **Healthy** | None of the above                                                              |
| **Unknown** | Unresolved, or analysis failed                                                 |

A status with reasons is more useful than another 0–100 score: "archived" tells you what to do,
and "62" doesn't. The thresholds are starting points, kept together in `core/config.py`.

Small, finished libraries will sometimes be flagged. That is acceptable: the status means "look
at this", not "remove this".

### Report

Rows are sorted worst first. Values here are illustrative:

```
Package     Repository         Status    Reasons                          Social Signal
request     request/request    At risk   deprecated; last commit 2020-02  80.1
left-lib    someone/left-lib   Watch     1 contributor in the last year   31.4
react       react/react        Healthy                                    97.0

3 dependencies: 1 at risk, 1 watch, 1 healthy, 0 unknown
```

`deps resolve` writes repositories to stdout and unresolved packages to stderr, so its output
also works as a `public_repo_urls.txt` file. `deps analyze` exits 1 if any analysis failed.
Unhealthy or unresolved dependencies don't change the exit code.

### Storage

Repository metrics are cached in the existing table. The dependency list is **not** stored: the
file is the source of truth, and the report is built from it on each run.

- `deps analyze` doesn't set `group`. That column holds one value per repository, and two
  projects can share a dependency.
- `save_metrics` overwrites every field, so refreshing a repository without a group would erase
  its existing one. Keep the stored `group` when the new value is `None`.
- Comparing projects later would need a project-to-repository table. Nothing here blocks it.

The new columns break existing databases, because `_initialize_database` only creates missing
tables. T1.2 already requires users to drop the database and re-analyze, so **ship both schema
changes in the same release**. Startup should also detect missing columns and print the command
to run instead of failing with a SQL error.

## Prerequisites

These are tracked in [deferred-fixes.md](deferred-fixes.md):

| ID   | Why `deps analyze` needs it                                                         |
| ---- | ----------------------------------------------------------------------------------- |
| T1.1 | Cleanup deletes whatever directory `--workspace` names                               |
| T1.2 | Repositories with the same short name return each other's results                    |
| T1.3 | The service drops failures, so the report couldn't show them                         |
| T2.3 | Cached repositories are still cloned, and stale rows would report old health forever |
| T2.5 | One `wc` process per file is too slow across a whole dependency list                 |

`deps analyze` also needs each clone deleted as soon as its repository is done. Today, cleanup
waits for the whole batch, so a large lockfile would keep every clone on disk at once.

## Implementation plan

| Phase | Work                                                   | Done when                                                                                       |
| ----- | ------------------------------------------------------ | ----------------------------------------------------------------------------------------------- |
| 1     | Parsers, resolver, `deps resolve`                      | `sosig deps resolve requirements.lock` prints this repo's four direct dependencies              |
| 2     | Prerequisites and per-repository cleanup               | Each deferred fix meets its own "done when", and a batch never holds more than one clone         |
| 3     | New metrics, schema check, health rules, `deps analyze` | `request` reports **At risk** as deprecated and inactive, and a second run clones nothing       |

Phase 1 doesn't touch the existing pipeline, so it can ship on its own.

**Tests:** one small fixture file per format, a stubbed deps.dev client for the resolver, and
table-driven cases for the health rules, including the exact threshold boundaries.

## Alternatives considered

| Alternative                              | Why not                                                                                   |
| ---------------------------------------- | ----------------------------------------------------------------------------------------- |
| Rank dependencies by `social_signal`     | Scores a deprecated package 80.1                                                          |
| Change the `social_signal` formula       | Breaks comparison with published results, and mixes two different questions               |
| Query PyPI, npm, and crates.io directly  | Three clients and three metadata formats, and Go still needs its own rules                |
| Use OpenSSF Scorecard as the health score | It focuses on security practices. Its "Maintained" check could be a useful later signal   |
| Skip cloning and use only the GitHub API | Faster, but replaces the existing metrics pipeline. Revisit if cloning is too slow        |

## Open questions

1. Are 1 and 2 years the right thresholds? Run phase 3 on a few real projects before settling.
2. Is a `--fail-on at-risk` flag for CI worth adding? It's left out until there is a use for it.

## References

- [Deferred fixes](deferred-fixes.md)
- [deps.dev API v3][deps-dev]
- [uv: locking and syncing](https://docs.astral.sh/uv/concepts/projects/sync/)
- [pip requirements file format](https://pip.pypa.io/en/stable/reference/requirements-file-format/)
- [npm `package-lock.json`](https://docs.npmjs.com/cli/configuring-npm/package-lock-json)
- [Cargo.toml vs Cargo.lock](https://doc.rust-lang.org/cargo/guide/cargo-toml-vs-cargo-lock.html)
- [Go modules reference: `go.mod` files](https://go.dev/ref/mod#go-mod-file)
- [`gh repo view`](https://cli.github.com/manual/gh_repo_view)
- [OpenSSF Scorecard checks](https://github.com/ossf/scorecard/blob/main/docs/checks.md)

[deps-dev]: https://docs.deps.dev/api/v3/
