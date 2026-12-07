---
name: setup
description: Use when the owner asks to set up pm-steward, start tracking work on GitHub, create the GitHub Project board for this repo, or says "set up the project board", "configure issue tracking", "create labels and milestones". Run once per repository, and again to change areas or settings.
---

# Set up pm-steward in a repository

Prepares labels, milestones, a GitHub Project with Status and Size fields, the Project README, and the config file `.github/pm-steward.json`.

## Steps

1. Read the repository's top-level folders. Propose at most 6 areas as short lowercase names (letters, digits, hyphens; for example `api`, `docs`, `ci`). Ask the owner to confirm or edit the list once, in one question. Do not ask again.
2. Dry run first and read the output:

   ```
   python "${CLAUDE_PLUGIN_ROOT}/scripts/pm.py" setup --areas <a,b,c> --dry-run
   ```

   Optional flags: `--repo owner/name`, `--project <number>` (reuse an existing Project), `--title <name>` (name of a new Project), `--security-dir <path>`, `--backlog <path>`, `--partner codex|agy|none`, `--backfill-size` (fill Size on existing cards from their issue body).
3. If the dry run is clean, run the real thing with the same flags minus `--dry-run`:

   ```
   python "${CLAUDE_PLUGIN_ROOT}/scripts/pm.py" setup --areas <a,b,c>
   ```

   Setup snapshots the Status options before changing them. When it changes them, it prints a `status options:` line whose `snapshot` value is the snapshot file (in the system temp folder). If a status looks wrong afterwards, restore from that file:

   ```
   python "${CLAUDE_PLUGIN_ROOT}/scripts/pm.py" restore-status <snapshot>
   ```
4. Show the owner every line that starts with `manual:` or `warning:`. These are steps only the owner can do in the GitHub UI (workflows) or in git (ignoring the security folder).
5. Make sure the `backlog_file` (default `docs/backlog.md`) is git-ignored too, the same way as the security folder; if it is not, tell the owner to add it to `.gitignore`.
6. Commit `.github/pm-steward.json` on a new branch (not the default branch), push it, and open a pull request. The owner merges it. Do not merge it yourself.

## Rules

- The `gh` token needs the `project` scope. If setup says it is missing, tell the owner to run `gh auth refresh -s project`.
- Never commit design docs, specs or the security folder.
- Setup is safe to re-run: existing labels, milestones and Project are reused.
