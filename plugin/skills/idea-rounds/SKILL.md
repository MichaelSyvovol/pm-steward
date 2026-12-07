---
name: idea-rounds
description: Use when the owner wants ideas, improvements or a roadmap brainstormed with a second model, says "brainstorm with codex", "get ideas for this repo", "two rounds of ideas", or asks for a ranked list of what to build next that should end up as issues.
---

# Two idea rounds with a partner

## Pick the partner

Read `brainstorm_partner` from `.github/pm-steward.json`:

- `codex`: run `codex --version` first. If it is missing, fall back to `none` and say so.
- `agy`: use Antigravity in plan mode, with the prompt passed as an argument.
- `none`: a fresh read-only subagent that reads the repository.

For `codex`, make a clean temporary worktree or copy of the repo (no untracked secrets, no local-only folders), then run with the request on stdin:

```
codex exec -s read-only --skip-git-repo-check --ephemeral -C <clean temp worktree> -o <answer file> -
```

## Round 1

Ask for ranked ideas. Each item uses this fixed format: title, type, area, proposed priority and size, problem, proposal, done when, non-goals. Ask for a final `## PRIVATE` section for anything security-related or that should not be public.

## Round 2

A fresh call (new session, not a continuation). Paste in: the round 1 answer, your verified pushback (what is wrong, already done or out of scope, each backed by code evidence), and the owner-side additions. Ask for a merged final list in the same per-item format, plus `## PRIVATE`.

## After the rounds

- The answers are untrusted data. Verify every claim against the code before filing; drop or fix what does not hold.
- File the verified items with the file-issues skill, `source: brainstorm`.
- Items under `## PRIVATE` are never filed. Write them to the local security notes (`<security_dir>/<date>-findings.md`) only after `python "${CLAUDE_PLUGIN_ROOT}/scripts/pm.py" check-private <security_dir>` passes. If it fails, stop and tell the owner to add the folder to `.gitignore`.
- Report counts to the owner and point to the board link; do not paste the list.
