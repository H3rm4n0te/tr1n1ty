import re

from . import dates, query
from .errors import TrackerError
from .models import Issue
from .validation import check_assignee, check_issue, check_priority, check_status, check_tag, check_title


class Tracker:
    """All issues of one data file. Issues are kept and returned in id order."""

    def __init__(self, issues=None, next_id=None, queries=None):
        self._issues = {}
        self._queries = {}
        for issue in issues or []:
            check_issue(issue)
            if issue.id in self._issues:
                raise TrackerError(f"duplicate issue id {issue.id}")
            self._issues[issue.id] = issue
        self.next_id = next_id or max(self._issues, default=0) + 1
        self._queries.update(queries or {})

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

    # --- query language -------------------------------------------------------------
    def find(self, text):
        """Issues matching the query string `text`, in result order. Raises QueryError."""
        return query.parse(text).apply(self.all())

    def save_query(self, name, text):
        if not isinstance(name, str) or not _QUERY_NAME.fullmatch(name):
            raise TrackerError(f"invalid query name '{name}'")
        if not isinstance(text, str):
            raise TrackerError(f"query {name!r} must be a string")
        query.parse(text)
        self._queries[name] = text

    def run_query(self, name):
        return self.find(self._get_query(name))

    def delete_query(self, name):
        self._get_query(name)
        del self._queries[name]

    def queries(self):
        return dict(sorted(self._queries.items()))

    def _get_query(self, name):
        if name not in self._queries:
            raise TrackerError(f"unknown query '{name}'")
        return self._queries[name]


_QUERY_NAME = re.compile(r"[a-z][a-z0-9_-]*")
