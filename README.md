# no-comments

Keeps a repository free of code comments. Adopt it with `.no-comments.json` at the repo root; the
git hook then refuses a commit that adds a comment, and a sweep removes the comments already there.
Code should read without prose: intent goes in names, types, tests and the commit message.

This is the Hermes-native direction of the Claude Code plugin
[`Pikago-hub/no-comments`](https://github.com/Pikago-hub/no-comments) (MIT) — same
`.no-comments.json` config keys, rebuilt for Hermes with stdlib Python and a pre-commit hook: no Bun,
no Claude Code hooks, no GitHub Action.

## Files

```
SKILL.md                     what the agent reads (rule, adopt, sweep)
scripts/no_comments.py       check / sweep / install-hook (stdlib Python)
tests/test_no_comments.py    24 tests
references/policy.md         glossary and the exact definition of "added"
```

## Use

```bash
echo '{"mode": "diff"}' > .no-comments.json
python3 scripts/no_comments.py install-hook --repo .
python3 scripts/no_comments.py sweep --repo .          # dry run
python3 scripts/no_comments.py sweep --repo . --apply  # then set mode to "absolute"
```

`check --repo <dir> --staged` is what the hook runs; `--all` checks the whole tree.

`install-hook` follows `core.hooksPath` when the repo sets one, and chains an existing foreign
`pre-commit` hook as `pre-commit.chained` (run first) instead of overwriting it — so it coexists with
the `code-inventory` refresh hook.

## `.no-comments.json`

| key | default | meaning |
| --- | --- | --- |
| `mode` | `"diff"` | `diff`: only comments the change adds. `absolute`: every comment in a file the change touches. |
| `directives` | `[]` | extra regexes (matched against the comment text) for this repo's tool directives |
| `exempt` | `[]` | path patterns skipped: `db/migrations/*.sql`, `src/generated/`, `*.min.js` |

Tool directives (`# noqa`, `eslint-disable`, `@ts-expect-error`, shebangs, encoding lines, migration
markers) are always allowed.

## Credits

Standing on work from these repositories:

- [Pikago-hub/no-comments](https://github.com/Pikago-hub/no-comments) @ `88dc7d0` (MIT) — the policy
  vocabulary (Comment, Tool directive, Exempt file, Diff mode, Absolute mode, Sweep), the
  `.no-comments.json` shape (`mode`, `directives`, `exempt`), the default tool-directive list and the
  rule that a comment counts as added when its text appears more often after the change. This repo
  re-implements that design in stdlib Python for Hermes, with a git pre-commit hook instead of
  Claude Code hooks and a GitHub Action.
- [backnotprop/pstack](https://github.com/backnotprop/pstack) @ `b18b90c` (MIT) — its `no-comments`
  skill, reviewed as an alternative (subagent-driven review) before choosing the hook + sweep shape.
- [noah4520/concise-comments](https://github.com/noah4520/concise-comments) and
  [benchshot/tidy-comms](https://github.com/benchshot/tidy-comms) — other comment-policy skills
  surveyed when deciding what to keep and what to leave out.
- [Hermes Agent](https://github.com/NousResearch/hermes-agent) — the `SKILL.md` format this skill
  follows, and the symlink install convention.

## Limits

- JS regex literals (`/a\/b/`) are not parsed; a `//` inside one can be read as a comment.
- Shell `#` opens a comment only at the start of a word or after whitespace/operator, never inside
  a parameter expansion such as `${ref#origin/}`.
- `.vue` files are scanned as HTML plus `//` and `/* */` inside `<script ...>...</script>` blocks.
- First-line shebang and directive detection come from the comment text; a directive with an unusual
  shape goes in `directives`.
- `--no-verify` bypasses a git hook. Only a CI check cannot be skipped.

## Install as a skill

```bash
ln -s "$PWD" ~/.hermes/skills/software-development/no-comments
```

## License

MIT — see [`LICENSE`](LICENSE) (Copyright (c) 2026 Juan Diego Morales del Corral).
