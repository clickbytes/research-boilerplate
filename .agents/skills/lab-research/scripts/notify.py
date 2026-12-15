#!/usr/bin/env python3
"""Optional local milestone announcements for lab-research sessions."""
from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path


def command_for(message: str) -> list[str] | None:
    configured = os.environ.get("LAB_RESEARCH_NOTIFY_COMMAND", "").strip()
    if configured:
        parts = shlex.split(configured, posix=os.name != "nt")
        return [part.replace("{message}", message) for part in parts]
    if sys.platform == "win32":
        script = ("$ErrorActionPreference='Stop'; Add-Type -AssemblyName System.Speech; "
                  "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                  "$s.Speak($env:LAB_RESEARCH_EVENT)")
        return ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script]
    return None


def announce(event: str, *, muted: bool = False) -> bool:
    """Speak an event once per local state file. False means skipped/failed."""
    if muted or os.environ.get("LAB_RESEARCH_NOTIFY_MUTE", "").lower() in {"1", "true", "yes", "on"}:
        return False
    state = Path(os.environ.get("LAB_RESEARCH_NOTIFY_STATE", Path.home() / ".lab-research-notified.json"))
    try:
        prior = json.loads(state.read_text(encoding="utf-8")) if state.exists() else []
    except (OSError, ValueError):
        prior = []
    if not isinstance(prior, list):
        prior = []
    if event in prior:
        return False
    try:
        command = command_for(event)
        if not command:
            return False
        result = subprocess.run(command, check=False, capture_output=True, timeout=15,
                                env=dict(os.environ, LAB_RESEARCH_EVENT=event))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False
    if result.returncode:
        return False
    try:
        state.parent.mkdir(parents=True, exist_ok=True)
        state.write_text(json.dumps([*prior, event], ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("event", help="meaningful milestone text; elapsed time is not progress")
    parser.add_argument("--mute", action="store_true", help="skip this announcement")
    args = parser.parse_args()
    announce(args.event, muted=args.mute)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
