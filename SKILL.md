---
name: no-comments
description: "Write no code comments; a gate and sweep enforce it."
version: 0.1.2
author: Diego Morales, Hermes Agent
license: MIT
platforms: [linux, macos]
metadata:
  hermes:
    tags: [code-quality, comments, git-hooks, sweep, policy]
    related_skills: [requesting-code-review, simplify-code]
---

# no-comments

Keeps code free of comments in a repository that opts in with `.no-comments.json` at its root.
The policy is enforced by a pre-commit gate; a sweep removes the comments that exist. Code should
read without prose: put the intent in names, types, tests and the commit message instead.

## When to Use

- A repo has `.no-comments.json` and you are about to write or edit code in it.
- The user asks to adopt a repo ("no comments here") or to sweep the comments it still has.
- You are reviewing a diff in an adopted repo and a comment was added.

Don't use for: prose, markdown docs, or a repo without `.no-comments.json` (nothing is enforced
there and no gate runs).

## Prerequisites

- Python 3.10+ on `PATH` (`python3`). No third-party packages.
- A git repository. `git` on `PATH`.

## The rule to apply while editing

In an adopted repo, write **no comments** in code or config: no `#`, `//`, `/* */`, `<!-- -->`,
no doc comments and no docstrings. Tool directives are the exception and always allowed: lint
suppressions (`eslint-disable`, `# noqa`, `# type: ignore`, `@ts-expect-error`, `prettier-ignore`),
shebangs, encoding lines, `--migrate`/`goose` markers, and anything listed in the repo's
`.no-comments.json` `directives`.

If code needs explaining, change the code: rename, extract a function, add a type, add a test. Do not
add a comment that restates what the next line does.

## Commands

The skill's script is `scripts/no_comments.py` under this skill's directory (resolve it from the
`SKILL.md` path when the skill is symlinked):

```bash
python3 scripts/no_comments.py check --repo <repo> --staged      # gate: comments added in the index
python3 scripts/no_comments.py check --repo <repo> --all         # every tracked file (absolute mode)
python3 scripts/no_comments.py sweep --repo <repo>               # dry run: what it would remove
python3 scripts/no_comments.py sweep --repo <repo> --apply       # remove them
python3 scripts/no_comments.py install-hook --repo <repo>        # install the pre-commit gate where git looks (core.hooksPath aware)
```

Exit codes: `check` returns 1 on violations, 0 clean; `sweep` returns 0 after reporting; `check`
without `.no-comments.json` prints `skipped` and returns 0 unless `--require-config`.

## Adopt a repo

1. Write `.no-comments.json`:
   ```json
   {"mode": "diff", "directives": [], "exempt": []}
   ```
   `mode` is `diff` (only comments a change adds) or `absolute` (every comment in a touched file);
   `directives` are extra regexes for this repo's allowed tool directives; `exempt` lists paths
   nobody edits by hand (`db/migrations/*.sql`, `src/generated/`).
2. `install-hook --repo <repo>` so `git commit` runs the gate.
   It writes into `core.hooksPath` when the repo sets one (the `code-inventory` pre-commit
   template does) and, if a different pre-commit hook is already there, keeps it as
   `pre-commit.chained` and runs it first.
3. Run `sweep --repo <repo>` (dry run), read the list, then `--apply`, and switch `mode` to
   `absolute` once the tree is clean. Include the rule in the repo's `AGENTS.md` so future agents
   know it before their first edit.
4. Prove it: `check --repo <repo> --all` prints `clean`.

## Sweep what exists

- Full-line comments go, with their line; trailing comments are trimmed.
- Tool directives stay: `# noqa`, `eslint-disable`, shebangs, encoding lines.
- Strings that contain comment markers are preserved (`"http://x"`, `'a # b'`).
- Re-anchor tests that searched for comment text before applying; they will point at code that
  no longer has the sentence. `sweep` prints the per-file count so the diff is auditable.

## Pitfalls

- **A comment inside a docstring in Python is a docstring.** Standalone triple-quoted strings are
  detected as comments; assigned strings and template literals containing markers are not false
  positives in the tests' cases, but regex literals in JS (`/a\/b/`) are not parsed.
- **`--no-verify` bypasses the gate.** It is a local hook; a CI check is the only thing that cannot
  be skipped.
- **`check` without the config does nothing** (prints skipped, exit 0) — that is what keeps the
  hook harmless in repos that never adopted the policy.
- **`mode: absolute` judges every comment in a file you touch**, not just yours. That is intended
  after a sweep, and noisy if you have not swept yet — adopt in `diff` mode first.
- **The gate only sees what is staged.** Files edited after `git add` are checked on the next
  `git add`.

## Verification

- `python3 -m unittest discover -s tests` in the skill repo passes (15 tests).
- In a temp repo with a comment staged: `check --staged` exits 1 and names the file and line; with a
  directive (`# noqa`) it exits 0; `git commit` with the hook installed is refused and
  `--no-verify` passes.
- In an adopted repo after `sweep --apply` and `mode: absolute`: `check --all` prints `clean`.
