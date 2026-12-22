# PROGRESS — no-comments

Status: **v0.1.0, local repo, tests green (15/15), not installed in profiles yet.**

## What works today
- `check` in diff mode (only comments a change adds; count-based, so keeping or deleting is fine).
- `check` in absolute mode (every comment in a touched file).
- Directive allow-list + per-repo `directives`; default `exempt` paths and per-repo `exempt` globs.
- `sweep` (dry run by default, `--apply`) with per-file counts; keeps directives and strings.
- `install-hook` writes a pre-commit hook that runs `check --staged --require-config`.
- Languages: Python, JS/TS, Java, C#, C/C++, Go, Rust, Kotlin, Swift, PHP, Scala, Dart, Groovy,
  CSS/SCSS/Less, SQL, Lua, HTML/XML/Vue/Svelte, Shell, Ruby, Perl, R, YAML/TOML/INI, PowerShell.
- Dogfooded: this repository has `.no-comments.json` (`absolute`) and its own hook installed;
  `check --all` prints `clean`.

## Roadmap
- [x] v0.1.1 — install-hook honours core.hooksPath and chains an existing pre-commit hook.
- [ ] v0.2 — CI workflow template (`no-comments.yml`) for repos where `--no-verify` must not win.
- [ ] v0.2 — test re-anchoring on sweep: find tests that assert a comment's text and point them at code.
- [ ] v0.3 — JS regex literals and template literal `${}` in the scanner (known false positive).
- [ ] v0.3 — install across profiles (symlink) once adopted by a repo that bots edit.

## Open questions
- Should `absolute` mode also check comment-only diffs (moving a directive) as unchanged?
- Should the gate warn instead of block on the first commit of a sweep branch?
