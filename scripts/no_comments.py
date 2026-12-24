#!/usr/bin/env python3
import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from fnmatch import fnmatch
from pathlib import Path

FAMILIES = {
    "python": {"line": ("#",), "block": (), "triple": True},
    "hash": {"line": ("#",), "block": (), "triple": False},
    "slash": {"line": ("//",), "block": (("/*", "*/"),), "triple": False},
    "css": {"line": ("//",), "block": (("/*", "*/"),), "triple": False},
    "sql": {"line": ("--",), "block": (("/*", "*/"),), "triple": False},
    "lua": {"line": ("--",), "block": (), "triple": False},
    "html": {"line": (), "block": (("<!--", "-->"),), "triple": False},
    "shell": {"line": ("#",), "block": (), "triple": False, "shell": True},
}

EXT_FAMILY = {
    ".py": "python", ".pyi": "python",
    ".js": "slash", ".jsx": "slash", ".ts": "slash", ".tsx": "slash", ".mjs": "slash",
    ".cjs": "slash", ".java": "slash", ".cs": "slash", ".c": "slash", ".h": "slash",
    ".cpp": "slash", ".hpp": "slash", ".cc": "slash", ".go": "slash", ".rs": "slash",
    ".kt": "slash", ".kts": "slash", ".swift": "slash", ".php": "slash", ".scala": "slash",
    ".dart": "slash", ".groovy": "slash", ".gradle": "slash", ".proto": "slash",
    ".css": "css", ".scss": "css", ".less": "css",
    ".sql": "sql", ".lua": "lua",
    ".html": "html", ".htm": "html", ".xml": "html", ".vue": "vue", ".svelte": "html",
    ".svg": "html", ".xaml": "html",
    ".sh": "shell", ".bash": "shell", ".zsh": "shell", ".rb": "hash", ".pl": "hash",
    ".r": "hash", ".yml": "hash", ".yaml": "hash", ".toml": "hash", ".ini": "hash",
    ".cfg": "hash", ".conf": "hash", ".mk": "hash", ".tf": "hash", ".hcl": "hash",
    ".ps1": "hash", ".nix": "hash", ".awk": "hash", ".dockerfile": "hash",
}

NAME_FAMILY = {"dockerfile": "hash", "makefile": "hash", "gemfile": "hash", "rakefile": "hash", "jenkinsfile": "slash"}

DEFAULT_DIRECTIVES = (
    r"^eslint-disable", r"^eslint-enable", r"^prettier-ignore", r"^biome-ignore",
    r"^noqa\b", r"^type:\s*ignore", r"^@ts-expect-error", r"^@ts-ignore",
    r"^shellcheck\s+disable", r"^go:(build|embed|generate)", r"^pragma\b",
    r"^noinspection", r"^suppress\b", r"^!\s?", r"^-\*-.*-\*-", r"^coding[:=]",
    r"^yaml-language-server", r"^reference\s+path=", r"statement-breakpoint",
    r"^goose", r"^go:generate",
)

DEFAULT_EXEMPT = (
    "node_modules/", "dist/", "build/", "vendor/", "third_party/", "generated/",
    "*.min.js", "*.min.css", "package-lock.json", "yarn.lock", "pnpm-lock.yaml",
    "poetry.lock", "Cargo.lock", "*.lock", "go.sum",
)


def family_of(path: Path) -> str | None:
    name = path.name.lower()
    if name in NAME_FAMILY:
        return NAME_FAMILY[name]
    return EXT_FAMILY.get(path.suffix.lower())


SHELL_WORD_BREAK = set(" \t\r\n;&|()<>`{}")
VUE_SCRIPT_OPEN = re.compile(r"<script\b[^>]*>", re.IGNORECASE)
VUE_SCRIPT_CLOSE = re.compile(r"</script\s*>", re.IGNORECASE)


def _offset(spans, base):
    return [(s + base, e + base, inner) for s, e, inner in spans]


def scan_vue(text: str) -> list[tuple[int, int, str]]:
    spans = []
    pos = 0
    for m in VUE_SCRIPT_OPEN.finditer(text):
        if m.start() < pos:
            continue
        spans.extend(_offset(scan(text[pos:m.start()], "html"), pos))
        close = VUE_SCRIPT_CLOSE.search(text, m.end())
        body_end = close.start() if close else len(text)
        spans.extend(_offset(scan(text[m.end():body_end], "slash"), m.end()))
        pos = close.end() if close else len(text)
    spans.extend(_offset(scan(text[pos:], "html"), pos))
    return spans


def scan(text: str, family: str) -> list[tuple[int, int, str]]:
    if family == "vue":
        return scan_vue(text)
    spec = FAMILIES[family]
    line_markers, block_markers = spec["line"], spec["block"]
    triple = spec["triple"]
    shell = spec.get("shell", False)
    spans = []
    i, n = 0, len(text)
    depth = 0
    param_depth = 0

    def line_start(idx: int) -> int:
        k = text.rfind("\n", 0, idx)
        return k + 1

    def standalone(idx: int) -> bool:
        return text[line_start(idx):idx].strip() == ""

    while i < n:
        if triple and (text.startswith('"""', i) or text.startswith("'''", i)):
            q = text[i:i + 3]
            j = text.find(q, i + 3)
            end = n if j == -1 else j + 3
            if standalone(i) and depth == 0:
                spans.append((i, end, text[i + 3:end - 3 if j != -1 else end]))
            i = end
            continue
        if shell and text.startswith("${", i):
            param_depth += 1
            i += 2
            continue
        if shell and param_depth > 0 and text[i] == "}":
            param_depth -= 1
            i += 1
            continue
        c = text[i]
        if c in ('"', "'") or (c == "`"):
            j = i + 1
            while j < n:
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == c:
                    j += 1
                    break
                if text[j] == "\n" and c != "`":
                    j += 1
                    break
                j += 1
            i = j
            continue
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth = max(0, depth - 1)
        hit = False
        for lm in line_markers:
            if text.startswith(lm, i):
                if shell and (param_depth > 0 or not (i == 0 or text[i - 1] in SHELL_WORD_BREAK)):
                    continue
                j = text.find("\n", i)
                end = n if j == -1 else j
                spans.append((i, end, text[i + len(lm):end]))
                i = end
                hit = True
                break
        if hit:
            continue
        for bm, be in block_markers:
            if text.startswith(bm, i):
                j = text.find(be, i + len(bm))
                end = n if j == -1 else j + len(be)
                inner = text[i + len(bm):(j if j != -1 else n)]
                spans.append((i, end, inner))
                i = end
                hit = True
                break
        if hit:
            continue
        i += 1
    return spans


def normalize(text: str) -> str:
    return " ".join(text.split())


def _unmark(t: str) -> str:
    for marker in ("<!--", "-->", "/*", "*/", "//", "--", "#"):
        if t.startswith(marker):
            return t[len(marker):].strip()
    return t


def is_directive(text: str, extra: list[str] | tuple = ()) -> bool:
    t = normalize(text)
    if not t:
        return True
    candidates = (t, _unmark(t))
    for pat in list(DEFAULT_DIRECTIVES) + list(extra):
        if any(re.search(pat, c) for c in candidates):
            return True
    return False


def line_of(text: str, idx: int) -> int:
    return text.count("\n", 0, idx) + 1


def load_config(repo: Path) -> dict | None:
    p = repo / ".no-comments.json"
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text() or "{}")
    except json.JSONDecodeError as e:
        raise SystemExit(f".no-comments.json: {e}")
    if not isinstance(data, dict):
        raise SystemExit(".no-comments.json must be a JSON object")
    return data


def exempt(path: str, patterns) -> bool:
    for pat in list(DEFAULT_EXEMPT) + list(patterns):
        p = pat
        if p.endswith("/"):
            p = p + "*"
            if path.startswith(p) or ("/" + p) in path or fnmatch(path, "*" + "/" + p):
                return True
            continue
        if "/" in p:
            if fnmatch(path, p):
                return True
        elif fnmatch(path, p) or fnmatch(path.rsplit("/", 1)[-1], p):
            return True
    return False


def git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if r.returncode != 0:
        return ""
    return r.stdout


def show_blob(repo: Path, ref: str, path: str) -> str | None:
    r = subprocess.run(["git", "-C", str(repo), "show", f"{ref}:{path}"], capture_output=True, text=True, errors="replace")
    return r.stdout if r.returncode == 0 else None


def changed_files(repo: Path, mode: str) -> list[tuple[str, str, str]]:
    if mode == "staged":
        out = git(repo, "diff", "--cached", "--name-status", "-M", "--diff-filter=ACMR")
        base = "HEAD"
    else:
        out = git(repo, "diff", "--name-status", "-M", "--diff-filter=ACMR")
        base = "HEAD"
    rows = [l.split("\t") for l in out.splitlines() if l.strip()]
    result = []
    for r in rows:
        if len(r) < 2:
            continue
        path = r[-1] if r[0][:1] in ("R", "C") else r[1]
        result.append((path, base, "index" if mode == "staged" else "worktree"))
    return result


def read_new(repo: Path, path: str, where: str) -> str | None:
    if where == "index":
        out = git(repo, "show", f":{path}")
        return out if out != "" else None
    try:
        return (repo / path).read_text(errors="replace")
    except OSError:
        return None


def comments_in(text: str, family: str, extra: list[str]) -> list[tuple[int, str, str]]:
    out = []
    for start, end, inner in scan(text, family):
        if is_directive(inner, extra):
            continue
        out.append((line_of(text, start), normalize(inner), text[start:end]))
    return out


def check_one(repo: Path, rel: str, old: str | None, new: str, cfg: dict) -> list[str]:
    fam = family_of(Path(rel))
    if not fam:
        return []
    extra = cfg.get("directives") or []
    mode = cfg.get("mode", "diff")
    found = comments_in(new, fam, extra)
    if mode == "absolute":
        return [f"{rel}:{ln}: {txt}" for ln, txt, _ in found]
    old_counts = Counter()
    if old:
        old_counts = Counter(normalize(i) for _, _, i in scan(old, fam) if not is_directive(i, extra))
    added, seen = [], Counter()
    for ln, txt, _ in found:
        seen[txt] += 1
        if seen[txt] > old_counts.get(txt, 0):
            added.append(f"{rel}:{ln}: {txt[:90]}")
    return added


def cmd_check(args) -> int:
    repo = Path(args.repo).resolve()
    cfg = load_config(repo)
    if cfg is None:
        if args.require_config:
            print("no-comments: no .no-comments.json in this repo", file=sys.stderr)
            return 1
        print("no-comments: no .no-comments.json — repo not adopted, skipped")
        return 0
    patterns = cfg.get("exempt") or []
    rows = changed_files(repo, "staged" if args.staged else "worktree")
    files = []
    for rel, base, where in rows:
        if exempt(rel, patterns):
            continue
        files.append((rel, base, where))

    if getattr(args, "all", False):
        listed = git(repo, "ls-files").splitlines()
        files = [(f, "HEAD", "worktree") for f in listed if not exempt(f, patterns)]

    violations = []
    for rel, base, where in files:
        new = read_new(repo, rel, where)
        if new is None:
            continue
        old = show_blob(repo, base, rel) if base else None
        violations.extend(check_one(repo, rel, old, new, cfg))

    if args.json:
        print(json.dumps({"violations": violations}, indent=2))
    elif violations:
        print("no-comments: comments added — remove them or make them tool directives\n")
        for v in violations:
            print("  " + v)
    else:
        print("no-comments: clean")
    return 1 if violations else 0


def strip_file(text: str, family: str, extra) -> tuple[str, int]:
    spans = [(s, e, inner) for s, e, inner in scan(text, family) if not is_directive(inner, extra)]
    if not spans:
        return text, 0
    info = []
    for s, e, inner in spans:
        ls = text.rfind("\n", 0, s) + 1
        le = text.find("\n", e)
        le = len(text) if le == -1 else le
        before = text[ls:s].strip()
        after = text[e:le].strip()
        info.append((s, e, ls, le, before == "" and after == "", inner))
    removed_ranges = [(ls, le) for _, _, ls, le, full, _ in info if full]

    def next_code_line(start: int) -> str | None:
        i = start
        n = len(text)
        while i < n:
            j = text.find("\n", i)
            j = n if j == -1 else j
            if not any(rl <= i <= re_ for rl, re_ in removed_ranges):
                line = text[i:j]
                if line.strip():
                    return line
            i = j + 1
        return None

    out = []
    pos = 0
    removed = 0
    for s, e, ls, le, full, inner in info:
        out.append(text[pos:ls] if full else text[pos:s])
        if full:
            keep_as_pass = False
            if family == "python" and text.startswith(('"""', "'''"), s):
                indent = text[ls:s]
                nxt = next_code_line(le + 1 if le < len(text) else len(text))
                if nxt is None or len(nxt) - len(nxt.lstrip(" \t")) < len(indent):
                    keep_as_pass = True
            out.append(text[ls:s] + "pass" + ("\n" if le < len(text) else "") if keep_as_pass else "")
            pos = le + 1 if le < len(text) else len(text)
        else:
            pos = e
        removed += 1
    out.append(text[pos:])
    text2 = "".join(out)
    text2 = re.sub(r"[ \t]+(\n|$)", r"\1", text2) if spans else text2
    return text2, removed


def cmd_sweep(args) -> int:
    repo = Path(args.repo).resolve()
    cfg = load_config(repo)
    if cfg is None:
        print("no-comments: no .no-comments.json — repo not adopted", file=sys.stderr)
        return 1
    patterns = cfg.get("exempt") or []
    extra = cfg.get("directives") or []
    listed = git(repo, "ls-files").splitlines()
    if args.paths:
        wanted = {str(Path(p)) for p in args.paths}
        listed = [f for f in listed if f in wanted or any(f.startswith(w) for w in wanted)]
    total = 0
    touched = []
    for rel in listed:
        if exempt(rel, patterns):
            continue
        fam = family_of(Path(rel))
        if not fam:
            continue
        p = repo / rel
        try:
            text = p.read_text()
        except OSError:
            continue
        new, n = strip_file(text, fam, extra)
        if n and new != text:
            total += n
            touched.append((rel, n))
            if args.apply:
                p.write_text(new)
    for rel, n in touched:
        print(f"  {rel}: {n} comment(s)")
    print(f"no-comments: {total} comment(s) in {len(touched)} file(s)" + ("" if args.apply else " (dry run; use --apply)"))
    return 0


def hooks_dir(repo: Path) -> Path:
    r = subprocess.run(["git", "-C", str(repo), "rev-parse", "--git-path", "hooks"], capture_output=True, text=True)
    if r.returncode == 0 and r.stdout.strip():
        p = Path(r.stdout.strip())
        return p if p.is_absolute() else repo / p
    return repo / ".git" / "hooks"


def cmd_install_hook(args) -> int:
    repo = Path(args.repo).resolve()
    script = Path(__file__).resolve()
    hooks = hooks_dir(repo)
    hooks.mkdir(parents=True, exist_ok=True)
    hook = hooks / "pre-commit"
    chained = hooks / "pre-commit.chained"
    ours = hook.exists() and "no-comments gate" in hook.read_text(errors="ignore")
    if hook.exists() and not ours:
        if args.force:
            hook.unlink()
        elif chained.exists():
            print(f"no-comments: {hook} is foreign and {chained.name} already exists; remove it or use --force", file=sys.stderr)
            return 1
        else:
            hook.replace(chained)
            print(f"no-comments: existing hook kept as {chained.name} and chained")
    body = (
        "#!/bin/sh\n"
        "# no-comments gate\n"
        "here=$(cd \"$(dirname \"$0\")\" && pwd)\n"
        'if [ -x "$here/pre-commit.chained" ]; then "$here/pre-commit.chained" "$@" || exit $?; fi\n'
        f'exec "{sys.executable}" "{script}" check --repo "{repo}" --staged --require-config\n'
    )
    hook.write_text(body)
    hook.chmod(0o755)
    print(f"no-comments: hook installed ({hook})")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(prog="no-comments")
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check")
    c.add_argument("--repo", default=".")
    c.add_argument("--staged", action="store_true")
    c.add_argument("--all", action="store_true")
    c.add_argument("--require-config", action="store_true")
    c.add_argument("--json", action="store_true")
    c.set_defaults(func=cmd_check)

    s = sub.add_parser("sweep")
    s.add_argument("--repo", default=".")
    s.add_argument("--apply", action="store_true")
    s.add_argument("paths", nargs="*")
    s.set_defaults(func=cmd_sweep)

    h = sub.add_parser("install-hook")
    h.add_argument("--repo", default=".")
    h.add_argument("--force", action="store_true")
    h.set_defaults(func=cmd_install_hook)

    a = ap.parse_args()
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
