"""Read-only heuristic scan. Never prints matching values."""
import re
import subprocess
from pathlib import Path
import sys

root = Path(sys.argv[1])
patch = subprocess.run(["git", "-C", str(root), "log", "--all", "-p", "--no-ext-diff"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stdout
patterns = [r"sk-(?:or-v1-|proj-)?[A-Za-z0-9_-]{20,}", r"AIza[A-Za-z0-9_-]{30,}",
            r"sk-ant-[A-Za-z0-9_-]{20,}"]
for pattern in patterns:
    print("Potential matches:", len(re.findall(pattern, patch)))
print("Heuristic only. Review history with a dedicated secret scanner before release.")
