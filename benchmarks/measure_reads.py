"""Reproduce the pre-ResearchGraph read sizes. Optional, outside the build.

    uv run --no-project --with tiktoken==0.12.0 python benchmarks/measure_reads.py

Only the pinned local snapshot is executed. No project text is sent to a model.
"""

import io
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

import tiktoken


ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = "0a74f8a374b21798ff71e0d1b04377edfd07f2b4"


def measure(root):
    encoding = tiktoken.get_encoding("o200k_base")

    def cli(*args):
        return subprocess.run(
            [sys.executable, "-X", "utf8", "research.py", *args], cwd=root,
            check=True, capture_output=True, encoding="utf-8"
        ).stdout

    def report(label, *reads):
        sizes = [len(encoding.encode_ordinary(s)) for s in reads]
        print(f"{label:<32} {sum(sizes):>5}   " + " + ".join(map(str, sizes)))

    print(f"{SNAPSHOT}  tiktoken {tiktoken.__version__}  {encoding.name}")
    print("LF-normalised output only          total   tokens per read")
    report("Session brief and work", (root / "build/BRIEF.md").read_text(encoding="utf-8"), cli("work"))
    report("Agent instructions, separately", (root / "AGENTS.md").read_text(encoding="utf-8"))
    whole = cli("show", "C-0008")
    section = cli("context", "C-0008#argument")
    # Check that the selected passage has not been shortened to make it cheaper.
    passage = whole.split("## Argument\n", 1)[1].split("\n## ", 1)[0].strip()
    if not passage or section.partition("\n")[2].strip() != passage:
        raise ValueError("the two reads do not contain the same argument")
    report("Whole C-0008", whole)
    report("C-0008#argument", section)
    report("Q-0003 grid evidence trail",
           cli("context", "Q-0003#where-it-stands"),
           cli("context", "C-0013"), cli("context", "C-0014"),
           cli("context", "C-0012#statement"))
    report("Timeline, all observations", cli("timeline"))
    report("Timeline, cutoff 1661", cli("timeline", "--as-of", "1661"))


if __name__ == "__main__":
    archive = subprocess.check_output(["git", "archive", "--format=zip", SNAPSHOT], cwd=ROOT)
    with tempfile.TemporaryDirectory(prefix="newton-reads-") as directory:
        with zipfile.ZipFile(io.BytesIO(archive)) as files:
            files.extractall(directory)
        measure(Path(directory))
