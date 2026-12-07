# pm-steward

![pm-steward banner](assets/github-social-preview.jpg)

A Claude Code plugin that keeps a repository's work in order on GitHub: one issue standard, labels, milestones and a GitHub Projects board, filled from code reviews, brainstorms, a local backlog and the owner's requests.

It ships five skills (`setup`, `file-issues`, `review-intake`, `idea-rounds`, `work-issue`) and one stdlib-only Python CLI over `gh` for the deterministic work: validating and filing issues, moving cards, checking that private folders are git-ignored.

## Install

```
claude plugin marketplace add <path-or-owner/repo>
claude plugin install pm-steward@pm-steward-local
```

## Requirements

- Python 3.10 or newer (standard library only).
- The `gh` CLI, logged in, with the `project` scope: `gh auth refresh -s project`.

## The standard

- One GitHub Project per repository; issues and the Project are the system of record.
- Issue body, in English: `## Problem` (file:line for code), `## Proposal`, `## Done when` (observable or testable), `## Non-goals`, `## Priority` (`P<n> — <reason>`), `## Size` (`S`, `M` or `L`), then a last line `Source: <review|brainstorm|backlog|owner request> (YYYY-MM-DD)`.
- Labels: exactly one type (`bug`, `enhancement`, `documentation`), exactly one `area:<name>` from the repo's list (at most 6, confirmed by the owner once), exactly one of `P1`, `P2`, `P3`.
- Priority: P1 blocks a release, daily use or other work. P2 is wanted in the current or next milestone. P3 is nice to have or undated. Tie-break: a security or data-loss fix comes before features.
- Size: S is one small PR. M is one PR touching several files. L needs a spec and plan and is split into sub-issues; it is never worked as one issue.
- Milestones: `Release polish`, `Features`, `Later`.
- Status: Todo, In Progress, In Review, Done. The agent sets In Progress when work starts and In Review when the PR opens. Every PR body says `Closes #N`. GitHub sets Done.
- Filing: duplicates are skipped on an exact title match and similar titles are flagged for judgment. Owner requests are filed directly. A backlog item is removed from the backlog file once filed.
- Reviews: every finding is verified against the code first. Unverifiable findings go to local notes with the check that would settle them. Security findings go to a local, git-ignored folder, never to issues, the Project or PR text.

## CLI reference

Run as `python plugin/scripts/pm.py <subcommand>` (skills use `"${CLAUDE_PLUGIN_ROOT}/scripts/pm.py"`).

| Subcommand | Purpose |
|---|---|
| `setup --areas a,b,c [--repo owner/name] [--project N] [--title T] [--security-dir P] [--backlog P] [--partner codex\|agy\|none] [--backfill-size] [--dry-run]` | Create labels, milestones, the Project, Status and Size fields and the Project README; write `.github/pm-steward.json` |
| `file <issues.json> [--dry-run]` | Validate and file issues, add them to the board with Status and Size |
| `move <N> --status "In Progress"\|"In Review"` | Move a card; Done is set by GitHub |
| `add-source <N> --source S --date YYYY-MM-DD` | Append a `Source:` line to an issue that has none |
| `restore-status <snapshot>` | Restore Status options from a snapshot taken by `setup` |
| `check-private <path>` | Exit 0 only if git ignores the path |

Config keys in `.github/pm-steward.json`: `repo`, `project` (`owner`, `number`), `areas`, `milestones`, `security_dir` (default `docs/security`), `backlog_file` (default `docs/backlog.md`), `brainstorm_partner` (`codex`, `agy` or `none`).

## Working with the GitHub Project

- The Project lives at `https://github.com/users/<owner>/projects/<n>`.
- Settings: `https://github.com/users/<owner>/projects/<n>/settings` holds the name, short description, Project README and visibility. `setup` writes a "How to work with this board" section into the Project README between `<!-- pm-steward:start -->` and `<!-- pm-steward:end -->`; text outside the markers is left alone.
- Workflows: `https://github.com/users/<owner>/projects/<n>/workflows`. Workflows can only be enabled or retargeted in the UI. Keep "Item closed" and "Pull request merged" on, so Done is GitHub's job. Check that "Pull request linked to issue" does not skip In Review.
- Adding a Status option: Settings, then Fields, then Status. Changing options through the API can drop the Status of existing cards unless every existing option is sent with its id, so `setup` snapshots the statuses first and restores them.
- Views: use the board layout grouped by Status, filtered by milestone or by `label:P1`.

## What stays local

Security findings and unverified review notes (both inside the security folder, `review-notes.md` next to the dated findings files), the backlog file, and specs, plans and research. These live in git-ignored folders and are never committed, pushed or attached to PRs.

## Development

```
python -m pytest tests -q
```

CI runs the tests on every pull request.

## License

MIT
