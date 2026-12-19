# How Wax Drop gets built

Wax Drop is built by scheduled agents that work through the plan without waiting for approval,
one pull request at a time. This is its runbook; humans are welcome to follow it too.

## Where the work is

- **The plan:** `openspec/changes/desktop-app/` (`proposal.md`, `design.md`, `specs/`, `tasks.md`).
  `tasks.md` is a checklist in numbered groups; each task ends with a `verify:` clause.
- **Bugs and requests:** GitHub issues on `one-t/wax-drop`. Labels:
  - `bug`: fix it. Bugs come before new task groups.
  - `needs-mat`: blocked on the owner (a decision, a real Mac/Windows test, an account setting).
    Not worked on; checked each run in case the owner answered in a comment.
  - `agent`: opened or worked by the agent.

## Lanes (two agents in parallel)

Two scheduled agents build at the same time, each in its own clone and on its own items:

| Lane | Clone | Works on | Branch prefixes |
|---|---|---|---|
| **platform** | `~/auto_dj` | all `bug` issues, task groups 5 and 8, CI/release workflows | `bug-`, `group-5-`, `group-8-` |
| **app** | `~/wax-drop-app` (git worktree, detached HEAD) | task groups 6 and 7 (screens, scheduler, notifications) | `group-6-`, `group-7-` |

- "Open PR" and "next item" below mean **your lane's** PR and items; the other lane's PRs are
  not yours to touch. Task group 9 is hand testing: nobody's lane, it becomes `needs-mat` issues.
- A task in your lane that needs something from the other lane first (for example the Settings
  screen showing tool versions before 5.2 exists): build your part against what is on `main`,
  note the gap in the PR, and move on. Don't build the other lane's task.
- **Before merging, bring the branch up to date**: `git fetch && git merge origin/main` (a merge,
  not a rebase: force-pushes are blocked for the agents). On conflicts keep both sides' work (in
  `tasks.md` keep every tick), re-run the tests, push, and wait for CI again.
- The app lane's clone is a worktree, so `main` can't be checked out there: start each item with
  `git fetch && git switch --detach origin/main`, then branch.

## One unit of work per run

1. **Finish what is open first.** If an `agent` PR is open: CI green → review the diff once more
   and merge it (merge commit); CI red → read the logs (`gh run view --log-failed`), fix, push.
   Nothing new starts while a PR is open.
2. **Otherwise pick the next item:** the oldest open `bug` issue without `needs-mat`; if none, the
   first unticked task in `tasks.md` (the rest of its group goes in the same PR when the group is
   small; a big group is split into several PRs, in order).
3. **Branch** from fresh `main`: `bug-<n>-<slug>` or `group-<n>-<slug>`.
4. **Test first.** Every behaviour change gets a test. Before pushing: `uv run --extra dev pytest -q`,
   `uvx ruff check --select F,E9 auto_dj tests`, `openspec validate --all` and `openspec validate desktop-app --strict`.
   Pre-existing lint warnings are left alone; only new ones are fixed.
5. **Do the `verify:` clause for real.** Run the command, the build, the real download. What can
   only be checked on macOS or Windows is checked by CI on those runners. A task is ticked in
   `tasks.md` only when its verify step passed, and the PR says how.
6. **Open the PR** with what changed, how each item was verified (real output) and what was not
   verified. `Fixes #n` for bugs. Label `agent`.
7. **Wait for CI** (`gh pr checks --watch`, at most ~25 minutes). Green → merge. Red → fix, or
   comment what is failing and stop; the next run continues.

## Rules

- Commits: author `Mat Wilson <28987580+one-t@users.noreply.github.com>`; every commit and merge
  body ends with `Co-Authored-By: Claude <noreply@anthropic.com>`.
- No direct pushes or force-pushes to `main`, no history rewrites, no repository-setting changes,
  no deleting branches other than merged PR branches.
- **No `v*` tags, no GitHub Releases, nothing published that friends and family download.** When a
  release is ready, a `needs-mat` issue says so.
- No secrets in the repo, issues or PRs. No new paid services or accounts.
- The spec (`proposal.md`, `design.md`, `specs/`) changes only to record what was learned while
  building (a library that didn't work, a corrected path). Anything that changes what users get
  goes to a `needs-mat` issue with a recommendation.
- A bug found outside the current item becomes its own `bug` issue with steps to reproduce; the PR
  doesn't widen.
- Stuck after two honest attempts? A `needs-mat` issue records what was tried, and the run moves on.
- Nothing is called working without real output that shows it.

## The website

`site/` is the GitHub Pages site (plain HTML, deployed by `.github/workflows/pages.yml` on push to
`main`). Its claims stay true: when a feature ships or a download exists, the site is updated;
nothing is advertised before it exists. Style tokens: `design/style.md`.
