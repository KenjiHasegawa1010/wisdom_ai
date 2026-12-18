"""Check Git publication candidates without displaying suspected secret values."""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = {
    "API key": re.compile(r"sk-(?:or-v1-|proj-|ant-)?[A-Za-z0-9_-]{20,}|AIza[A-Za-z0-9_-]{30,}"),
    "GitHub token": re.compile(r"gh[pousr]_[A-Za-z0-9_]{30,}|github_pat_[A-Za-z0-9_]{30,}"),
    "private key": re.compile(r"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----"),
}
PRIVATE_SUFFIX = re.compile(r"\.(?:db(?:-wal|-shm)?|sqlite3?(?:-wal|-shm)?|log|pem|p12|pfx|key)$", re.I)


def main():
    result = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, capture_output=True, check=True,
    )
    issues = []
    for raw in result.stdout.split(b"\0"):
        if not raw:
            continue
        name = raw.decode("utf-8", errors="surrogateescape")
        path = ROOT / name
        base = path.name.lower()
        if (base == ".env" or base.startswith(".env.") and base != ".env.example"
                or PRIVATE_SUFFIX.search(base) or "data" in Path(name).parts):
            issues.append(f"{name}: private file")
            continue
        if not path.is_file():
            continue
        data = path.read_bytes()
        if b"\0" in data:
            continue
        content = data.decode("utf-8", errors="replace")
        for label, pattern in PATTERNS.items():
            if pattern.search(content):
                issues.append(f"{name}: possible {label}")
    if issues:
        print("\n".join(issues))
        return 1
    print("Publication candidate checks passed. Manual review and history scanning are still required.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except subprocess.CalledProcessError:
        sys.exit("Git repository required. Run this check after initializing or cloning the repository.")
