"""The tokens of a batch, by kind of agent and by model, read from the local records that
Claude Code keeps of each session (`flow-audit.py` prints them; only counts leave here).

Claude Code writes, under `<its folder>/projects/<the checkout's path, dashed>/`, one
`<session>.jsonl` per session and one `<session>/subagents/agent-<id>.jsonl` per agent
launched, with the agent's kind beside it (`agent-<id>.meta.json`). Read on 2027-01-01 from
version 2.1.358. That format is documented nowhere: what cannot be read is `unknown`, never
zero, and stops nothing.

- A message is written once per block, each line with its figures so far: its identifier
  is counted once, with its last figures. A session resumed from another repeats its
  messages: the first file read keeps them, the sessions before the agents.
- A message belongs to the window its own date falls in: a batch spans several sessions,
  and a session several batches.
- The records are deleted after a time: `partial_from` is the date of the oldest one left
  when it is later than the window's start.
- Not in the `/code-review` row, each under its `agentType` instead: the agents it starts
  itself, and a run from a session with no terminal (`claude -p`), whose record has no name.
- Not in them: the reviewers that run in CI, and a session run from another folder or
  another machine.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

SESSION = "main session"
UNKNOWN = "unknown"
FIGURES = {  # the four kinds billed differently, never added into one figure
    "input": "input_tokens",
    "cache_written": "cache_creation_input_tokens",
    "cache_read": "cache_read_input_tokens",
    "output": "output_tokens",
}


def records_folder(root: Path) -> Path:
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    return home / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(root))


def kind_of(file: Path) -> str:
    """The kind of agent a file of `subagents/` records, as its `.meta.json` names it. Claude
    Code runs its own `/code-review` as a general agent of that name: it is told apart."""
    try:
        record = json.loads(file.with_suffix(".meta.json").read_text(encoding="utf-8"))
        kind = "/code-review" if record.get("name") == "code-review" else record.get("agentType")
    except (OSError, ValueError, AttributeError):
        kind = None
    return kind if isinstance(kind, str) else "unknown kind"


def messages(file: Path) -> dict[str, tuple[datetime, str, dict]]:
    """Each message the model wrote in one file, by identifier: its date, model and figures."""
    found = {}
    with file.open(encoding="utf-8", errors="replace") as lines:
        for line in lines:
            if '"assistant"' not in line:
                continue
            try:
                entry = json.loads(line)
                message = entry["message"]
                used = {name: message["usage"].get(key) for name, key in FIGURES.items()}
                at = datetime.fromisoformat(entry["timestamp"].replace("Z", "+00:00"))
                if any(value is not None and not isinstance(value, int) for value in used.values()):
                    continue
                if at.tzinfo and any(used.values()):  # a message Claude Code wrote itself used none
                    found[message["id"]] = (at, str(message["model"]), used)
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
    return found


def measure(folder: Path, windows: Sequence[tuple[datetime, datetime]]) -> list[dict]:
    """For each window, `by_kind`: one row per kind of agent and model, with the sessions or
    agents it ran and its four figures (one that a message lacks is `unknown`); or `{"unknown": why}`."""
    earliest = min(since for since, _ in windows)
    counted: dict[str, tuple[str, Path, datetime, str, dict]] = {}
    oldest: datetime | None = None
    older = False  # a file last written before every window: the records reach back that far
    try:
        files = sorted(folder.glob("*.jsonl")) + sorted(folder.glob("*/subagents/*.jsonl"))
        for file in files:
            if file.stat().st_mtime < earliest.timestamp():
                older = True
                continue
            kind = SESSION if file.parent == folder else kind_of(file)
            for identifier, (at, model, used) in messages(file).items():
                oldest = at if oldest is None else min(oldest, at)
                counted.setdefault(identifier, (kind, file, at, model, used))
    except OSError as error:
        return [{"unknown": f"the session records could not be read: {error}"} for _ in windows]
    return [window(counted.values(), since, until, None if older else oldest, folder) for since, until in windows]


def window(counted, since: datetime, until: datetime, oldest: datetime | None, folder: Path) -> dict:
    rows: dict[tuple[str, str], dict] = {}
    for kind, file, at, model, used in counted:
        if not since < at <= until:
            continue
        row = rows.setdefault((kind, model), {"files": set(), **dict.fromkeys(FIGURES, 0)})
        row["files"].add(file)
        for name in FIGURES:
            whole = row[name] != UNKNOWN and used[name] is not None
            row[name] = row[name] + used[name] if whole else UNKNOWN
    if not rows:
        return {"unknown": f"no session record of this window in {folder}"}
    found = {"by_kind": [
        {"kind": kind, "model": model, "runs": len(row.pop("files")), **row}
        for (kind, model), row in sorted(rows.items(), key=lambda item: item[1]["output"] if item[1]["output"] != UNKNOWN else 0, reverse=True)
    ]}
    return found | ({"partial_from": oldest.isoformat()} if oldest and oldest > since else {})
