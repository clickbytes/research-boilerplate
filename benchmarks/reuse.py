"""Replay repeated reads on the same published records before and after the change.

    uv run --no-project --with tiktoken==0.12.0 python benchmarks/reuse.py
"""

import json
from pathlib import Path
import re
import tempfile

import tiktoken

from evaluate import Session, archive, install_candidate
import warm


SNAPSHOT = "c6ca4e31f92d8e1a367c33019f7e5369d7f440fb"
REQUESTS = (
    ("find", "admission date", "--limit", "3"),
    ("get", "C-0012#statement", "C-0013#statement", "C-0014#statement"),
    ("work",),
    ("timeline",),
    ("trace", "Q-0003"),
    ("impact", "S-0004"),
)


def read(session, request, *flags):
    response = session.cli(*request, *flags)
    item = session.reads[-1]
    matches = re.findall(r"^receipt ([0-9a-f]{20})$", response, re.M)
    if item.status or len(matches) != 1:
        raise ValueError(f"{request} failed: {item.stderr or response}")
    token = matches[0]
    return response.replace(f"receipt {token}\n", ""), token, item.tokens


def compare(root, enc):
    archive(root, SNAPSHOT)
    initial, rows = {}, {}
    for route in ("previous", "candidate"):
        if route == "candidate":
            install_candidate(root)
        session = Session(root, route, enc, str)
        for request in REQUESTS:
            first, token, _ = read(session, request, "--receipt")
            follow, latest, total = read(session, request, "--since-receipt", token)
            if not first or initial.setdefault(request, first) != first or token != latest:
                raise ValueError(f"{request} initial response or selection changed")
            row = rows.setdefault(request[0], {})
            if route == "previous":
                names = re.search(r"^reused (.+)$", follow, re.M)
                if not names:
                    raise ValueError(f"{request} expected previous reuse list")
                row["passages"] = len(names[1].split(", "))
            elif follow != f"unchanged | reused all {row['passages']}\n":
                raise ValueError(f"{request} incorrect acknowledgement: {follow}")
            row[route] = dict(body_tokens=len(enc.encode_ordinary(follow)), total_tokens=total)
    return rows


if __name__ == "__main__":
    enc = tiktoken.get_encoding("o200k_base")
    with tempfile.TemporaryDirectory(prefix="reuse-") as directory:
        root = Path(directory)
        rows = compare(root / "unchanged", enc)
        for route in ("previous", "candidate"):
            for name, result in warm.measure(root / route, route, enc, SNAPSHOT).items():
                if result["errors"]:
                    raise ValueError(f"{route} {name}: {result['errors']}")
                if name in warm.REVIEWS:
                    rows.setdefault(name, {})[route] = dict(body_tokens=result["body_tokens"],
                                                             total_tokens=result["receipt_tokens"])
    print(json.dumps(dict(snapshot=SNAPSHOT, encoding=enc.name, results=rows), indent=2))
