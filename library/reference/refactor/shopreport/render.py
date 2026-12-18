def money(x):
    return f"{round(x, 2):.2f}"


def render_table(headers, rows):
    widths = [max(len(str(x)) for x in col) for col in zip(headers, *rows)]

    def line(cells):
        first = f"{cells[0]:<{widths[0]}}"
        return "  ".join([first] + [f"{c:>{w}}" for c, w in zip(cells[1:], widths[1:])])
    return "\n".join([line(headers), "  ".join("-" * w for w in widths)] + [line(r) for r in rows])


def render_csv(headers, rows):
    return "\n".join(",".join(str(c) for c in r) for r in [headers] + rows)
