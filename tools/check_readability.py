"""Check changed code for long lines and Python statements joined by semicolons."""

import io
import re
import subprocess
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CODE = {".py", ".tsx", ".ts", ".js", ".mjs", ".cjs", ".bat", ".ps1"}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT).decode("utf-8")


def changed_lines():
    result = {}
    name, line = None, 0
    for text in git("diff", "--no-ext-diff", "--unified=0").splitlines():
        if text.startswith("+++ b/"):
            name = text[6:]
        elif text.startswith("@@"):
            line = int(re.search(r"\+(\d+)", text).group(1))
        elif text.startswith("+") and name:
            result.setdefault(name, set()).add(line)
            line += 1
        elif text.startswith(" "):
            line += 1
    for name in git("ls-files", "--others", "--exclude-standard").splitlines():
        if Path(name).suffix in CODE:
            result[name] = set(range(1, len((ROOT / name).read_text(encoding="utf-8").splitlines()) + 1))
    return result


def main():
    problems = []
    count = 0
    for name, changed in changed_lines().items():
        path = ROOT / name
        if name.startswith(("web/dist/", "docs/")):
            continue  # Generated/minified output is checked by the UI build.
        if path.suffix not in CODE or not path.is_file():
            continue
        count += 1
        source = path.read_text(encoding="utf-8")
        for index, text in enumerate(source.splitlines(), 1):
            if index in changed and len(text) > 140:
                problems.append(f"{name}:{index}: {len(text)} characters (limit 140)")
        if path.suffix == ".py":
            for token in tokenize.generate_tokens(io.StringIO(source).readline):
                if token.type == tokenize.OP and token.string == ";" and token.start[0] in changed:
                    problems.append(f"{name}:{token.start[0]}: statements joined by a semicolon")
    if problems:
        print("\n".join(problems))
        return 1
    print(f"Readability passed for {count} changed code files (140 columns; no Python semicolon statements).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
