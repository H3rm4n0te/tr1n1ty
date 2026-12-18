from dataclasses import dataclass, field
from datetime import date
from typing import List, Optional

STATUSES = ("open", "in_progress", "done")


@dataclass
class Issue:
    id: int
    title: str
    status: str = "open"
    priority: int = 3           # 1 = most urgent ... 5 = least urgent
    assignee: str = ""          # "" = unassigned
    tags: List[str] = field(default_factory=list)
    created: Optional[date] = None
    due: Optional[date] = None  # None = no due date

    @property
    def is_open(self):
        return self.status != "done"
