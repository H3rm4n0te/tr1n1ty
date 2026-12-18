import re

from .errors import TrackerError
from .models import STATUSES

_ASSIGNEE = re.compile(r"[A-Za-z][A-Za-z0-9_.-]*")
_TAG = re.compile(r"[a-z0-9][a-z0-9-]*")


def check_title(title):
    if not isinstance(title, str) or not title.strip():
        raise TrackerError("title must not be empty")
    return title.strip()


def check_priority(priority):
    if not isinstance(priority, int) or isinstance(priority, bool) or not 1 <= priority <= 5:
        raise TrackerError(f"priority must be 1-5, got {priority!r}")
    return priority


def check_status(status):
    if status not in STATUSES:
        raise TrackerError(f"unknown status {status!r} (use one of: {', '.join(STATUSES)})")
    return status


def check_assignee(name):
    if name != "" and not (isinstance(name, str) and _ASSIGNEE.fullmatch(name)):
        raise TrackerError(f"invalid assignee {name!r}")
    return name


def check_tag(tag):
    if not isinstance(tag, str) or not _TAG.fullmatch(tag):
        raise TrackerError(f"invalid tag {tag!r} (lowercase letters, digits and '-')")
    return tag


def check_issue(issue):
    check_title(issue.title)
    check_status(issue.status)
    check_priority(issue.priority)
    check_assignee(issue.assignee)
    for t in issue.tags:
        check_tag(t)
    if issue.created is None:
        raise TrackerError(f"issue #{issue.id} has no created date")
