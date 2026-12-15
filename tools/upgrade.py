"""Preview and apply a three-way framework upgrade from a local Git ref."""

from __future__ import annotations

from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def _git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    if result.returncode:
        raise ValueError(result.stderr.strip() or "git command failed")
    return result.stdout.strip()


def _framework(path: str) -> bool:
    """Files owned by the framework; project manuscript and research data stay local."""
    if path in {"research.py", "build.py", "init.py", "pyproject.toml", ".gitignore", "AGENTS.md", "CLAUDE.md"}:
        return True
    return any(path.startswith(prefix) for prefix in
               ("tools/", "docs/", "tests/", "templates/", ".github/",
                ".agents/skills/lab-research/"))


def _safe_path(root: Path, name: str) -> Path:
    rel = Path(name)
    if rel.is_absolute() or ".." in rel.parts or not _framework(name):
        raise ValueError("unsafe or project-owned upgrade path: " + name)
    target = root / rel
    if target.is_symlink():
        raise ValueError("upgrade path is a symlink: " + name)
    if target.exists() and not target.is_file():
        raise ValueError("upgrade target is not a regular file: " + name)
    parent = target.parent
    while parent != root and root in parent.parents:
        if parent.is_symlink():
            raise ValueError("upgrade path traverses a symlink: " + name)
        parent = parent.parent
    return target


def _blob(root: Path, rev: str, path: str) -> bytes | None:
    result = subprocess.run(["git", "show", f"{rev}:{path}"], cwd=root,
                            capture_output=True)
    if result.returncode:
        return None
    return result.stdout


def _merge(root: Path, local: bytes, base: bytes, source: bytes) -> bytes | None:
    # git merge-file's argument order is ours, base, theirs.
    import tempfile
    crlf = b"\r\n" in local
    local, base, source = (data.replace(b"\r\n", b"\n") for data in (local, base, source))
    with tempfile.TemporaryDirectory() as temp:
        names = [Path(temp, str(i)) for i in range(3)]
        for path, data in zip(names, (local, base, source)):
            path.write_bytes(data)
        result = subprocess.run(["git", "merge-file", "-p", *map(str, names)],
                                cwd=root, capture_output=True)
        if result.returncode:
            return None
        return result.stdout.replace(b"\n", b"\r\n") if crlf else result.stdout


def _named_readme(data, local):
    """Project the template through the same one-time transformation used by init.py."""
    if data is None or local is None or b"<!-- fork:start -->" in local:
        return data
    heading = local.splitlines()[:1]
    if not heading or not heading[0].startswith(b"# "):
        return data
    pattern = rb"^# [^\n]+\r?\n\r?\n<!-- fork:start -->.*?^<!-- fork:end -->\r?\n"
    return re.sub(pattern, lambda _: heading[0] + b"\n\n", data, count=1, flags=re.M | re.S)


def _checkout_bytes(data: bytes | None, local: bytes | None) -> bytes | None:
    """Compare Git blobs with Windows checkouts while retaining local line endings."""
    if data is None or local is None or b"\0" in data or b"\0" in local:
        return data
    normalized_data = data.replace(b"\r\n", b"\n")
    if b"\r\n" in local:
        return normalized_data.replace(b"\n", b"\r\n")
    return normalized_data


def run(argv: list[str]) -> dict:
    """Return a deterministic preview, or apply after explicit full-SHA confirmation.

    Syntax: upgrade [--source REF] [--base REF] [--apply --sha FULL_SHA]
    """
    source = "HEAD"
    base = None
    apply = False
    sha = None
    i = 1 if argv and argv[0] == "upgrade" else 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--apply":
            apply = True
            i += 1
        elif arg in ("--source", "--base", "--sha") and i + 1 < len(argv):
            value = argv[i + 1]
            if arg == "--source": source = value
            elif arg == "--base": base = value
            else: sha = value
            i += 2
        else:
            raise ValueError("usage: upgrade [--source REF] [--base REF] [--apply --sha FULL_SHA]")
    if apply and (not sha or len(sha) != 40 or any(c not in "0123456789abcdefABCDEF" for c in sha)):
        raise ValueError("--apply requires --sha with the reviewed full 40-character source SHA")
    if not apply and sha:
        raise ValueError("--sha is used only with --apply")

    root = ROOT
    source_sha = _git(root, "rev-parse", "--verify", "--end-of-options", source + "^{commit}")
    if apply and source_sha.lower() != sha.lower():
        raise ValueError("source ref no longer matches the reviewed SHA")
    head = _git(root, "rev-parse", "HEAD")
    base_sha = (_git(root, "rev-parse", "--verify", "--end-of-options", base + "^{commit}") if base else
                _git(root, "merge-base", head, source_sha))
    if subprocess.run(["git", "merge-base", "--is-ancestor", base_sha, source_sha], cwd=root).returncode:
        raise ValueError("base must be an ancestor of the source ref")
    if base is None and subprocess.run(["git", "merge-base", "--is-ancestor", base_sha, head], cwd=root).returncode:
        raise ValueError("could not find a common ancestor; specify the previously applied upstream SHA with --base")

    changed = _git(root, "diff", "--no-renames", "--name-only", "-z", base_sha, source_sha)
    paths = sorted({p for p in changed.split("\0") if p and _framework(p)})
    updates: dict[str, bytes | None] = {}
    conflicts: list[str] = []
    for name in paths:
        target = _safe_path(root, name)
        old, theirs = _blob(root, base_sha, name), _blob(root, source_sha, name)
        local = target.read_bytes() if target.is_file() else None
        if name == "tools/readme-template.md":
            old, theirs = _named_readme(old, local), _named_readme(theirs, local)
        old = _checkout_bytes(old, local)
        theirs = _checkout_bytes(theirs, local)
        if old is None:
            if local is None:
                updates[name] = theirs
            elif local == theirs:
                continue
            else:
                conflicts.append(name)
        elif theirs is None:
            if local == old:
                updates[name] = None
            elif local is not None:
                conflicts.append(name)
        elif local is None:
            conflicts.append(name)
        elif local == old:
            updates[name] = theirs
        elif local == theirs:
            continue
        else:
            merged = _merge(root, local, old, theirs)
            if merged is None:
                conflicts.append(name)
            elif merged != local:
                updates[name] = merged

    result = {"mode": "apply" if apply else "preview", "source_sha": source_sha,
              "base_sha": base_sha, "updates": sorted(updates), "conflicts": sorted(conflicts),
              "instructions": "Review the updated files, then run python build.py --check."}
    if apply:
        if conflicts:
            raise ValueError("upgrade has conflicts; resolve them manually: " + ", ".join(sorted(conflicts)))
        backups: dict[Path, bytes | None] = {}
        created_dirs: list[Path] = []
        try:
            for name, data in updates.items():
                path = _safe_path(root, name)
                backups[path] = path.read_bytes() if path.is_file() else None
                if data is None:
                    path.unlink()
                else:
                    missing = []
                    parent = path.parent
                    while not parent.exists() and parent != root:
                        missing.append(parent)
                        parent = parent.parent
                    created_dirs.extend(reversed(missing))
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(data)
        except Exception:
            for path, data in reversed(list(backups.items())):
                if data is None:
                    if path.exists(): path.unlink()
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(data)
            for directory in reversed(created_dirs):
                try:
                    directory.rmdir()
                except OSError:
                    pass
            raise
    return result
