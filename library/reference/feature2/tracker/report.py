from .models import STATUSES


def summary(tracker):
    """One line per status with its count, then the total."""
    issues = tracker.all()
    lines = [f"{s}: {sum(1 for i in issues if i.status == s)}" for s in STATUSES]
    lines.append(f"total: {len(issues)}")
    return "\n".join(lines)


def overdue(tracker, today):
    """Issues that are not done and whose due date is before today, by due date then id."""
    late = [i for i in tracker.all() if i.is_open and i.due is not None and i.due < today]
    return sorted(late, key=lambda i: (i.due, i.id))
