"""Offline review and checkpointing of conversation export revisions."""
import argparse
from contextlib import contextmanager
from hashlib import sha256
import hmac
import json
import os
from pathlib import Path
import re
import tempfile

WHOLE = "conversations.json"
PART = re.compile(r"conversations[-_](\d+)\.json")
DIGEST = re.compile(r"[a-f0-9]{64}")

def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode()

def digest(raw):
    return sha256(raw).hexdigest()

def read_input(folder):
    if not folder.is_dir():
        raise ValueError("Inbox must be an existing directory.")
    paths = sorted(p for p in folder.iterdir() if p.name == WHOLE or PART.fullmatch(p.name))
    if any(p.is_symlink() or not p.is_file() for p in paths):
        raise ValueError("Export parts must be regular files.")
    if len(paths) > 1 and any(p.name == WHOLE for p in paths):
        raise ValueError("Do not mix single-file and numbered exports.")
    numbers = sorted(int(PART.fullmatch(p.name)[1]) for p in paths if p.name != WHOLE)
    if numbers and (numbers[0] not in (0, 1) or any(n != numbers[0] + i for i, n in enumerate(numbers))):
        raise ValueError("Numbered parts must be contiguous, starting at zero or one.")
    return paths

def load_state(path):
    if not path.exists():
        return set()
    data = json.loads(path.read_bytes())
    if not isinstance(data, dict) or set(data) != {"version", "revisions"} or data["version"] != 1:
        raise ValueError("Unsupported checkpoint.")
    values = data["revisions"]
    if not isinstance(values, list) or not all(isinstance(x, str) and DIGEST.fullmatch(x) for x in values):
        raise ValueError("Invalid checkpoint.")
    return set(values)

def build_plan(folder, state):
    seen = load_state(state)
    revisions, sources = set(), []
    rows = 0
    for p in read_input(folder):
        raw = p.read_bytes()
        data = json.loads(raw)
        if not isinstance(data, list) or not all(isinstance(row, dict) and row for row in data):
            raise ValueError("Every export part must contain an array of conversation objects.")
        revisions.update(digest(encoded(row)) for row in data)
        sources.append(digest(raw))
        rows += len(data)
    new = revisions - seen
    approval = digest(encoded({"version": 1, "checkpoint": sorted(seen),
                               "inputs": sorted(sources), "new_revisions": sorted(new)}))
    return {"files": len(sources), "rows": rows, "new_revisions": len(new),
            "already_checkpointed": len(revisions & seen), "duplicate_rows": rows-len(revisions),
            "approval": approval}, seen | new

@contextmanager
def writer_lock(path):
    lock = path.with_name(path.name + ".lock")
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    try:
        yield
    finally:
        lock.unlink()

def write_state(path, revisions):
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(encoded({"version": 1, "revisions": sorted(revisions)}) + b"\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)

def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["plan", "apply"])
    parser.add_argument("inbox", type=Path)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--approve")
    args = parser.parse_args(argv)
    try:
        folder, state = args.inbox.resolve(), args.state.resolve()
        if args.state.is_symlink() or state == folder or folder in state.parents:
            raise ValueError("Keep the checkpoint outside the inbox; do not use a symlink.")
        if args.mode == "plan":
            summary, _ = build_plan(folder, state)
        else:
            if not args.approve or not DIGEST.fullmatch(args.approve):
                raise ValueError("Apply requires the reviewed plan digest.")
            with writer_lock(state):
                summary, revisions = build_plan(folder, state)
                if not hmac.compare_digest(summary["approval"], args.approve):
                    raise ValueError("Plan changed; rerun plan and review it.")
                if summary["new_revisions"]:
                    write_state(state, revisions)
        print(json.dumps(summary, sort_keys=True))
        return 0
    except FileExistsError:
        parser.exit(2, "Another writer holds the checkpoint lock.\n")
    except (ValueError, OSError, RecursionError):
        # Do not echo raw errors containing private paths or source text.
        parser.exit(2, "No checkpoint written. Check export layout, state and approval.\n")

if __name__ == "__main__":
    raise SystemExit(run())
