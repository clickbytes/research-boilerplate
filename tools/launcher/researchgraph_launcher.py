"""Run the current trusted project's own version of the tools."""
from pathlib import Path
import subprocess
import sys


def main():
    here = Path.cwd()
    for root in (here, *here.parents):
        if all((root / p).is_file() for p in ("research.py", "tools/query.py", "IDS.txt")):
            return subprocess.call([sys.executable, str(root / "research.py"), *sys.argv[1:]], cwd=root)
        if (root / ".git").exists():
            break
    sys.exit("Run researchgraph within a trusted ResearchGraph checkout.")
