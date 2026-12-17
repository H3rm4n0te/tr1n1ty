from . import dates
from .errors import TrackerError
from .models import Issue
from .validation import check_assignee, check_issue, check_priority, check_status, check_tag, check_title


class Tracker:
    """All issues of one data file. Issues are kept and returned in id order."""

    def __init__(self, issues=None, next_id=None):
        self._issues = {}
        for issue in issues or []:
            check_issue(issue)
            if issue.id in self._issues:
                raise TrackerError(f"duplicate issue id {issue.id}")
            self._issues[issue.id] = issue
        self.next_id = next_id or max(self._issues, default=0) + 1

    def add(self, title, priority=3, assignee="", tags=(), due=None, created=None):
        issue = Issue(self.next_id, check_title(title), "open", check_priority(priority),
                      check_assignee(assignee), [], created or dates.today(), due)
        for t in tags:
            if check_tag(t) not in issue.tags:
                issue.tags.append(t)
        self._issues[issue.id] = issue
        self.next_id += 1
        return issue

    def get(self, issue_id):
        try:
            return self._issues[issue_id]
        except KeyError:
            raise TrackerError(f"no issue #{issue_id}") from None

    def all(self):
        return [self._issues[k] for k in sorted(self._issues)]

    def set_status(self, issue_id, status):
        issue = self.get(issue_id)
        issue.status = check_status(status)
        return issue

    def assign(self, issue_id, name):
        issue = self.get(issue_id)
        issue.assignee = check_assignee(name)
        return issue

    def tag(self, issue_id, tag):
        issue = self.get(issue_id)
        if check_tag(tag) not in issue.tags:
            issue.tags.append(tag)
        return issue

    def untag(self, issue_id, tag):
        issue = self.get(issue_id)
        if tag not in issue.tags:
            raise TrackerError(f"issue #{issue_id} has no tag {tag!r}")
        issue.tags.remove(tag)
        return issue

    def filter(self, status=None, tag=None):
        return [i for i in self.all()
                if (status is None or i.status == status) and (tag is None or tag in i.tags)]
