from .dates import format_date

HEADER = ("ID", "Status", "Pri", "Due", "Assignee", "Tags", "Title")


def _row(cells):
    i, status, pri, due, who, tags, title = cells
    return f"{i:>4}  {status:<11}  {pri:>3}  {due:<10}  {who:<8}  {tags:<14}  {title}".rstrip()


def issue_table(issues):
    """The table printed by `list`: a header line, then one line per issue, in the given order.
    An empty list prints the single line `no issues`."""
    if not issues:
        return "no issues"
    lines = [_row(HEADER)]
    for i in issues:
        lines.append(_row((str(i.id), i.status, str(i.priority), format_date(i.due), i.assignee or "-",
                           ",".join(i.tags) or "-", i.title)))
    return "\n".join(lines)


def issue_details(issue):
    return "\n".join([
        f"#{issue.id} {issue.title}",
        f"  status:   {issue.status}",
        f"  priority: {issue.priority}",
        f"  assignee: {issue.assignee or '-'}",
        f"  tags:     {', '.join(issue.tags) or '-'}",
        f"  created:  {format_date(issue.created)}",
        f"  due:      {format_date(issue.due)}",
    ])
