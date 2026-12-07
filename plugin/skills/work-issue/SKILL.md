---
name: work-issue
description: Use when the owner asks to work on, implement or fix a GitHub issue by number ("work on #12", "take issue 12", "fix this issue"), so the board Status follows the work.
---

# Work one issue and keep the board in step

1. Read the issue. If its Size is `L`, do not work it as one issue: tell the owner it needs a spec and plan and a split into sub-issues.
2. Start: move the card.

   ```
   python "${CLAUDE_PLUGIN_ROOT}/scripts/pm.py" move <N> --status "In Progress"
   ```

3. Create a branch from the latest default branch (`feat/...`, `fix/...`, `docs/...`), implement, run the tests, commit. Never commit or push to the default branch.
4. Push the branch and open a pull request. The PR body must contain `Closes #N`. Keep the wording neutral; do not describe security issues in the PR.
5. Move the card:

   ```
   python "${CLAUDE_PLUGIN_ROOT}/scripts/pm.py" move <N> --status "In Review"
   ```

## Rules

- Never set Done. GitHub sets it when the issue closes.
- Never merge the PR. The owner merges.
- If `move` fails with `issue #N is not on the board`, the issue is not on the Project. Add the existing issue to the board first with `gh project item-add <project number> --owner <owner> --url <issue URL>` (do not file it again: that creates a duplicate), then move it.
- Only `In Progress` and `In Review` are accepted by `move`.
