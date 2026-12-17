"""JSON persistence.

File format (version 1):
    {"version": 1, "next_id": 4, "issues": [ISSUE, ...], "queries": {NAME: QUERY_TEXT, ...}}
"queries" was added later; files without it load with no saved queries.
ISSUE:
    {"id": 1, "title": "...", "status": "open", "priority": 3, "assignee": "",
     "tags": ["bug"], "created": "2026-10-01", "due": "2026-11-15" or null}
"""
import json
import os

from . import config, dates
from .errors import TrackerError
from .models import Issue
from .service import Tracker


def issue_to_dict(issue):
    return {"id": issue.id, "title": issue.title, "status": issue.status, "priority": issue.priority,
            "assignee": issue.assignee, "tags": list(issue.tags),
            "created": issue.created.isoformat(), "due": issue.due.isoformat() if issue.due else None}


def issue_from_dict(d):
    try:
        return Issue(id=d["id"], title=d["title"], status=d.get("status", "open"),
                     priority=d.get("priority", 3), assignee=d.get("assignee", ""),
                     tags=list(d.get("tags", [])), created=dates.parse_date(d["created"]),
                     due=dates.parse_date(d["due"]) if d.get("due") else None)
    except KeyError as e:
        raise TrackerError(f"issue record is missing {e.args[0]!r}") from None


def load(path):
    """Load a Tracker from path. A missing file gives an empty Tracker."""
    if not os.path.exists(path):
        return Tracker()
    try:
        with open(path) as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise TrackerError(f"{path}: not valid JSON ({e.msg})") from None
    if data.get("version") != config.STORE_VERSION:
        raise TrackerError(f"{path}: unsupported store version {data.get('version')!r}")
    queries = data.get("queries", {})
    if not isinstance(queries, dict) or not all(isinstance(v, str) for v in queries.values()):
        raise TrackerError(f"{path}: \"queries\" must map names to query strings")
    return Tracker([issue_from_dict(d) for d in data.get("issues", [])], data.get("next_id"), queries)


def save(tracker, path):
    data = {"version": config.STORE_VERSION, "next_id": tracker.next_id,
            "issues": [issue_to_dict(i) for i in tracker.all()], "queries": tracker.queries()}
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)
