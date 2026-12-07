---
name: file-issues
description: Use when the owner asks to file, create or log issues, "add this to the board", "turn this into an issue", moves items from the backlog file to GitHub, or makes a request that should become a tracked issue. Also the filing step used by the review-intake and idea-rounds skills.
---

# File issues in the pm-steward standard

## The standard

Each issue has these fields, all in English, all required:

- `title`: short, imperative.
- `type`: one of `bug`, `enhancement`, `documentation`.
- `area`: one of the repo's areas from `.github/pm-steward.json`.
- `priority`: `P1`, `P2` or `P3`, with `priority_reason` (one sentence).
  - P1: blocks a release, daily use or other work.
  - P2: wanted in the current or next milestone.
  - P3: nice to have, or has no date.
  - Tie-break: a security or data-loss fix comes before features.
- `size`: `S` is one small PR; `M` is one PR touching several files; `L` needs a spec and plan and is split into sub-issues, never worked as one issue.
- `milestone`: one of the configured milestones (default `Release polish`, `Features`, `Later`).
- `problem`: what is wrong or missing; give file:line when it is about code.
- `proposal`: what to do.
- `done_when`: observable or testable.
- `non_goals`: what this issue will not do.
- `source`: `review`, `brainstorm`, `backlog` or `owner request`; `source_date`: `YYYY-MM-DD`.

Security findings are never filed. They stay in the local security folder (see review-intake).

## Steps

1. Build the items. Owner requests are filed directly. Ask one question only when no testable "Done when" can be written; otherwise state your assumption in the issue and go on.
2. Write the list as a JSON array of objects with exactly the keys above to a temporary file outside the repository (for example in the system temp folder).
3. Always dry run first:

   ```
   python "${CLAUDE_PLUGIN_ROOT}/scripts/pm.py" file <issues.json> --dry-run
   ```

   - `skip (exists)` means an issue with the same title exists; nothing to do.
   - Judge every `similar:` line yourself. If it is the same work, remove the item (or add the source with `add-source`); if it is different work, keep it.
   - Validation errors are listed per item; fix them and repeat the dry run.
4. File for real:

   ```
   python "${CLAUDE_PLUGIN_ROOT}/scripts/pm.py" file <issues.json>
   ```

   The command creates the issue, adds it to the board with Status Todo and the Size.
5. For items that came from the backlog file (`backlog_file` in the config), remove each item from that file once it is filed.
6. If an existing issue gains another source, record it:

   ```
   python "${CLAUDE_PLUGIN_ROOT}/scripts/pm.py" add-source <number> --source <review|brainstorm|backlog|"owner request"> --date <YYYY-MM-DD>
   ```

## Reporting

Do not paste the list of filed issues to the owner. Say how many were filed, skipped and flagged, and tell them to check the board link (`https://github.com/users/<owner>/projects/<n>`). The owner prunes on the board; closed titles are never re-filed.
