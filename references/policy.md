# Policy terms

Words used by the skill, the CLI and the gate.

| Term | Meaning |
| --- | --- |
| Comment | A human-readable note in source or config, including doc comments and docstrings. |
| Tool directive | A comment a tool reads and acts on: lint suppressions, type pragmas, shebangs, encoding lines, migration markers, `noinspection`. Always allowed. |
| Exempt file | A file the policy ignores: generated, vendored, applied migrations or docs. Matched by `exempt` (plus defaults: `node_modules/`, `dist/`, `build/`, `vendor/`, `generated/`, `*.min.*`, lockfiles). |
| Adding a comment | Writing comment text the file did not already contain, including rewording an existing comment or moving it to another file. Keeping or deleting one is always fine. |
| Adopted repo | A repository with `.no-comments.json` at its root. |
| Diff mode | The gate rejects only comments a change adds. Where adoption starts. |
| Absolute mode | The gate rejects every comment in a file the change touches. Where a repo lands after a sweep. |
| Sweep | Removing every comment from an adopted repo while changing nothing else. |

## How "added" is counted

Each comment's text is normalised (whitespace collapsed). In `diff` mode a comment counts as added
when its text appears more times after the change than before:

```
old: # retry loop                     new: # retry loop
                                          # retry loop   <- added (2 > 1)
```

Rewording (`# retry loop` -> `# loop for retries`) is a new text and counts as added. So does
moving the comment to another file.

A `#` inside a shell parameter expansion (`${ref#origin/}`, `${x##*/}`, `${x# }`) is not a comment.
In `.vue` files `//` and `/* */` inside `<script ...>...</script>` count as comments alongside HTML
`<!-- -->`.

## What counts as a tool directive by default

- lint / format: `eslint-disable`, `eslint-enable`, `prettier-ignore`, `biome-ignore`
- type: `# type: ignore`, `@ts-expect-error`, `@ts-ignore`
- shell: `shellcheck disable`
- Go: `go:build`, `go:embed`, `go:generate`
- language pragmas: `pragma`, `noinspection`, `suppress`
- first-line markers: shebang (`!`), encoding (`-*- coding`), `coding:`/`coding=`
- config/IDE: `yaml-language-server`, `reference path=`
- migrations: `statement-breakpoint`, `goose`

Per-repo extras go in `.no-comments.json` `directives` as regexes matched against the comment text.

## What the sweep removes

Every comment except directives: full-line comments disappear with their line; trailing comments are
trimmed off; strings that contain comment markers (`"http://x"`, `'a # b'`) are untouched.

## What this never does

- It never checks markdown, docs or prose files.
- It never touches a repo without `.no-comments.json`.
- The gate is a local git hook: `git commit --no-verify` skips it, so only CI is unbypassable.
